# 烽火纪元项目管理台账（management）

> 更新时间：2026-12-23（GOV-004 登记 U-D10：解除角色美术试点暂缓、批准 CLI+bpy 权威生产 + Blender MCP GUI 真实雕刻/实时预览双通道路线；DUAL-MCP-01 Phase 0 门禁先行）
> 用途：沉淀任务状态、缺陷、独立复核记录与项目负责人决策的过程台账，避免状态散落在聊天、日志或单次提交说明中。
> 本目录只记录**过程**；当前事实、包哈希、设备安装状态与验收结论仍以 [docs/STATUS.md](../STATUS.md) 为唯一事实源。

## 1. 文档权威关系

发生冲突时按以下顺序处理，不得静默取舍：

1. 项目负责人明确批准并记录的架构决策/决策记录（[docs/adr/INDEX.md](../adr/INDEX.md)、[DECISIONS.md](DECISIONS.md)）。
2. [AGENTS.md](../../AGENTS.md) 工程行为、流程与架构不变量。
3. 目标设计文档 A v1.5 / B v1.5 / C v1.2 与 P00–P15（[目标设计索引](../烽火纪元美术与架构/00_项目文档索引.md)）。
4. 对应领域规范（`docs/art/**`、`docs/maps/**`、`docs/content/**`、`docs/testing/**` 等）。
5. [docs/STATUS.md](../STATUS.md)：当前实际事实的唯一事实源（CURRENT 与已做/未做）。
6. `docs/management/`：过程台账（任务状态、缺陷、复核、决策登记），不替代规范、不修改 STATUS 事实、不创造新规则。
7. [docs/archive/INDEX.md](../archive/INDEX.md)：历史归档，仅用于追溯，不作为当前规范、实现或验收门禁依据。

- `docs/PROJECT_LOG.md`：按时间记录批次摘要；本台账用于按任务/缺陷/决策检索与追踪。
- 若目标文档、规范与既有实现/证据冲突，记录到 [DEFECT_REGISTER.md](DEFECT_REGISTER.md) 或 [DECISIONS.md](DECISIONS.md) 的待裁决区，不自行选边或扩散修改；需要架构变化时按 AGENTS.md 先补 ADR。

## 2. 状态机

| 状态 | 含义 | 可设置方 |
|---|---|---|
| `PLANNED` | 已登记、尚未开始 | 执行者/负责人 |
| `IN_PROGRESS` | 正在实施，有未提交或未完成的交付 | 执行者 |
| `IN_REVIEW` | 交付已完成并自检/测试完成，等待项目负责人或独立复核 | 执行者**只能**把自身交付标到此状态 |
| `REWORK` | 复核不通过、需返工或方向被否 | 项目负责人/独立复核（执行者可登记返工实施，但不得自行改回通过） |
| `VERIFIED` | 经项目负责人或独立复核确认达标 | **仅项目负责人或独立复核人** |
| `DEFERRED` | 经项目负责人决定暂缓；保留原因与恢复条件 | 项目负责人 |
| `BLOCKED` | 因外部依赖/环境/授权阻塞，记录阻塞原因与解除条件 | 执行者/负责人 |

补充约定：

- **执行者自检 ≠ 独立复核**：脚本通过、Validator 全绿、AI 辅助检查、执行者自查都只能支撑 `IN_REVIEW`，不得由执行者写 `VERIFIED` 或 `CLOSED`。
- 缺陷状态使用：`OPEN`（未处理）、`IN_PROGRESS`、`IN_REVIEW`（已修待复核）、`RESOLVED`/`CLOSED`（仅负责人或独立复核确认）、`DEFERRED`（经决定暂缓）、`ACCEPTED`（负责人接受为已知限制/历史事实，通常不可恢复或不再修）。
- 任务若被后续批次取代，不删除旧记录；在状态与说明中写明取代关系（如 `REWORK`/`DEFERRED` 及后续任务 ID）。
- **BACKLOG** 不是可执行状态：它是未进入当前批准范围的工作清单，条目默认 `PLANNED` 或 `DEFERRED`，不得伪装为已完成。

## 3. 更新规则

1. 每个功能批次结束时：执行者更新 [TASK_BOARD.md](TASK_BOARD.md) 对应任务状态（最多到 `IN_REVIEW`）、证据路径、提交 SHA 与自检结果；发现/修复缺陷同步 [DEFECT_REGISTER.md](DEFECT_REGISTER.md)。
2. 项目负责人或独立复核完成后：由复核方在 [REVIEW_LOG.md](REVIEW_LOG.md) 填写复核结论，并在任务/缺陷中更新 `VERIFIED`/`RESOLVED`/`CLOSED`/`REWORK`。
3. 项目负责人决定只记录在 [DECISIONS.md](DECISIONS.md)（编号 `U-D*` 或后续编号）；执行者不得改写、弱化或自行解释已记录决定。
4. 每次修改台账必须同步更新仓库根 `SHA256SUMS.txt`（覆盖全部 tracked 文件，包含本目录）并运行 `python3 tools/verify_sha256sums.py`、`python3 tools/check_docs_links.py` 与 `git diff --check`。
5. 证据目录（`~/.warfire/smoke/**`）不入 Git，只记录本机路径与可核对的 SHA-256/结论；不在本台账复制长日志。
6. 未实际运行的测试、未实际查看的参考图、未实际安装的工具必须如实写明“未执行/未安装/未查看”，不得以计划或记忆代替事实。
7. 本目录文档为 Markdown 文本；新增内部链接必须使用仓库相对路径，保证 `tools/check_docs_links.py` 通过。

### 3.1 `art_assets/**` 负责人只读区（永久规则，2026-12-22 GOV-002）

- `art_assets/**` 是**项目负责人自行维护的参考图/参考资产工作区**：执行者对其**永久只读**，不得修改、删除、暂存、提交、stash、checkout、还原、备份或临时恢复其中任何文件；工作区出现负责人未提交的 `art_assets/**` 改动（含未跟踪参考图目录）属正常状态，不得清理、纳入执行者提交或作为执行者交付。
- 不得为了运行 `tools/verify_sha256sums.py` 或其他校验而临时移动/还原/替换 `art_assets/**`；SHA/哈希与提交内容校验必须在**干净的临时 git worktree** 或只读 HEAD/tree 对象上进行（例如提交后 `git worktree add` 临时目录校验，用后移除）。
- 执行者每次提交前必须核对 `git diff --cached --name-only` 不含任何 `art_assets/**`；`SHA256SUMS.txt` 中 `art_assets/**` 条目按已提交 HEAD 内容登记，不按负责人工作区的未提交改动重算。
- 参考图只作参考，最终美术效果与风格以 `docs/烽火纪元美术与架构/`、`docs/art/ART_DIRECTION.md` 与 P00–P15 的文字/图鉴刻画为准；参考图归负责人自行提交，执行者不代管。
- 执行者只能把自身交付标为 `IN_REVIEW`；`VERIFIED`/`RESOLVED`/`CLOSED` 只能由项目负责人或独立复核人填写（D-011 曾被执行者误写 `CLOSED`，已纠正；不得再犯）。

### 3.2 制作角色分离与阶段门禁（U-D8，2026-12-23 GOV-003）

- **制作角色**：「首席美术技术总监」负责制作方向、技术方案、任务拆分与执行自检；制作代理（含 Codex）不得自评 `PASS`、不得自行关闭缺陷或取代独立审查。
- **独立美术审查**：由另一只**只读代理**、**OpenCode 监督者**或**项目负责人**执行；独立复核结论才可写 `VERIFIED`/`CLOSED`，视觉验收由项目负责人确认实际画面。
- **阶段门禁**：每个后续阶段（人体基础网格/头部/服装/材质/绑定/动画/建筑/环境等）必须**单独立项、单独证据、单独通过项目负责人/独立复核**后，才可发布下一阶段任务书；不得跨阶段顺手推进。
- **本轮范围（GOV-003 + ART-ROUTE-01）**：只执行路线门禁与参考模型评估；不开始头部、服装、材质、绑定、建筑、环境任务；没有通过路线门禁前不得继续用 primitive/Subdivision/Voxel 拼接人体。
- **权威设计依据**：`A v1.5` + `ADR-0019/0020` + `docs/art/*` + `P00–P15`；参考图/参考模型只作参考，最终美术以 `docs/烽火纪元美术与架构` 的刻画与风格为准。
- **负责人参考模型**：`/Users/wangchangdian/Downloads/egypt_villager_trial/` 为负责人自供 GPT 生成 trial，**来源/许可未正式声明**，仅内部评估、只读、不修改原件、不复制/提交入仓、不直接作为正式资产、不自动外传（U-D9）。

### 3.3 角色路线恢复与双通道门禁（U-D10，2026-12-23 GOV-004）

- **解除角色美术试点暂缓**（此前口头暂缓不再生效）：角色路线重新开启，但**不走旧 R4-A 的 primitive/Subdivision/Voxel 拼接重复路线**，不做“再建一遍村民看是否少点玩偶感”的重复消耗。
- **批准双通道路线**：`CLI + bpy + BMesh/Geometry Nodes` 为**权威生产主线**；`Blender MCP GUI` 用于真实雕刻（Sculpt 等）+ 实时预览；GUI 中任何人工/脚本雕刻**必须回写为可复现脚本/构建流程**，不得以临时 GUI 修改掩盖脚本源缺失；**MCP 不替代 CLI 生产，不得成为构建/发布强制依赖**；MCP 必须固定版本、隔离、只回环、guarded/最小权限、用完清理。
- **阶段门禁**：先通过 `DUAL-MCP-01 Phase 0`（双通道预览 + GUI 雕刻可复现回写 + 降级/清理），再**另行立项**人体 Clay sculpt 试点；**R4-B1/B2 在 Phase 0 独立复核通过前保持 `PLANNED`，不启动**；不得顺手推进头部/服装/材质/绑定/动画/建筑/环境。
- **制作与独立审查分离**：制作代理自检；`PASS`/验收仅由项目负责人或只读独立审查/OpenCode 监督者填写；制作代理不得自评 PASS 或关闭缺陷。
- `ART-ROUTE-01` 的 `REFERENCE_ONLY` 结论与 trial 许可/只读记录保留；`D-008` 保持 `REWORK/IN_REVIEW`；不冻结风格、不批量、不宣称视觉通过。

## 4. 文件索引

- [TASK_BOARD.md](TASK_BOARD.md)：历史与当前任务、分批提交、证据路径、复核结论与 BACKLOG。
- [DEFECT_REGISTER.md](DEFECT_REGISTER.md)：D-001 起缺陷/缺口台账（严重级别、状态、证据、根因、下一步）。
- [REVIEW_LOG.md](REVIEW_LOG.md)：历次独立复核结论与后续复核模板。
- [DECISIONS.md](DECISIONS.md)：项目负责人决策登记（U-D1～U-D10、真机状态事实、`art_assets/**` 只读规则、阶段门禁、参考模型许可与双通道路线）。
