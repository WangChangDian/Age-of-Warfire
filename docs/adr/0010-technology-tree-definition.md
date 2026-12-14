# ADR-0010：最小 TechnologyTreeDefinition

- 状态：已批准
- 日期：2026-12-14
- 提出人：项目负责人与 Codex
- 关联蓝图版本：v1.4

## 背景与问题

`civ.warfire` 已引用 `technology_tree.core.warfire`，但 Registry、Schema 和内容包没有对应定义，形成悬空引用。同时 `BattleController` 与 `SimpleAI` 直接写死 `age.1`、`age.2` 和 `tech.core.improved_tools`，新增时代或文明时会迫使修改核心业务代码，违反内容数据与核心代码分离约束。

P1-B0 需要先建立可验证的最小科技树契约，再扩展 `age.3`/`age.4` 和新科技内容。

## 决策

新增版本化 `TechnologyTreeDefinition`，内容 ID 前缀为 `technology_tree.`。树由节点、根节点引用和节点边组成：

- `root_node_ids` 必须且只能有一个根节点；
- 每个节点引用一个 `AgeDefinition` 和该时代可研究的 `TechnologyDefinition` ID；
- 节点显式声明进入该节点所需的已完成科技和已完成建筑；
- `next_node_ids` 表达时代推进方向；
- MVP 每个时代恰好一个节点，后续多分支科技树必须另立 ADR 扩展；
- Validator 必须拒绝重复节点、未知 Age/Technology/Building 引用、科技与时代不匹配、多个根、多个父节点、不可达节点、前置倒置和有环图；
- 每个 Technology 必须被至少一个树节点引用，每个 Age 必须被至少一个树节点覆盖；
- Civilization 的 `technology_tree_id` 必须是已注册的 `TechnologyTreeDefinition`；
- `BattleController`、`SimpleAI`、Simulation 只从 Registry 的树、Age、Technology 和 Building Definition 读取时代名称、成本、研究项、前置与解锁单位，不得保留上述内容 ID 硬编码。

本次不新增 `age.3`/`age.4`、不实现科技树 UI 编辑器、不引入任意表达式或脚本节点，也不改变 `RESEARCH_TECH` 命令名和网络协议字段。

## 备选方案

1. 移除 `technology_tree_id`，仅依赖 Age 解锁列表和 Technology 前置。放弃原因：无法表达“进入时代所需建筑/科技”和时代节点推进关系，后续多分支科技树仍会返工。
2. 在 AgeDefinition 中复制时代前置科技/建筑。放弃原因：同一 Age 被多个文明共享时，前置关系会绑定到共享 Age，无法表达文明差异。
3. 立即实现完整多分支科技图。放弃原因：当前只有两个时代和一个科技，超出 P1-B0 最小闭环；先用单根、每时代一节点的可验证模型，扩展前另立 ADR。

## 影响范围

- 模块：ContentRegistry、Simulation、SimpleAI、BattleController、内容构建与校验工具。
- 内容 Schema：新增 `technology-tree.schema.json`、模板、Registry 和跨引用校验。
- 网络协议/回放：不新增字段；内容 Catalog Hash 变化，`simulation_version` 随时代前置规则升级。
- Android/iOS：不改变原生桥；真机 UI 需重新验证研究/升时代按钮文案与状态。
- 数据迁移：现有 `civ.warfire` 保持同一 `technology_tree_id`，新增对应内容定义即可消除悬空。
- 工具链/构建：构建器扫描 `content/technology_trees/`；`tools/ci.sh` 增加科技树负向测试。

## 兼容与迁移

旧内容包若缺少与 `technology_tree_id` 对应的定义必须拒绝加载，不得静默回退。旧回放若 `simulation_version` 或 Catalog Hash 不匹配，按既有回放拒绝流程处理，不静默套用新规则。当前切片尚未发布正式内容兼容承诺；迁移以重新构建内容包和回放夹具为准。

## 验证与回滚

- Schema：模板正向校验，缺字段/非法节点负向校验通过。
- Validator：悬空引用、科技时代不匹配、多根、多父、前置倒置和有环图负向测试通过。
- Simulation：有/无前置科技与建筑的时代升级、科技树外研究拒绝、固定 Seed 的结果可复现。
- UI/AI：只从 Definition/Registry 生成研究项、时代按钮和 AI 选择。
- 真机：Android/iOS 研究、升时代、错误提示和 AI 对局 smoke。
- 回滚：保留旧内容包与旧 `simulation_version` 运行时；不得通过重新引入硬编码恢复缺失树引用。
