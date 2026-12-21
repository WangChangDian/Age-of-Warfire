# ADR-0024：文档权威关系、状态体系、冲突处理与归档治理

- 状态：**已批准（TARGET / GOVERNANCE）**
- 日期：2026-12-21
- 批准人：项目负责人
- 关联文档：[docs/INDEX](../INDEX.md)、[决策登记](../烽火纪元美术与架构/audit/DECISION_REGISTER.md)、[冲突矩阵](../烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)、[UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)

## 1. 文档权威关系

1. [AGENTS.md](../../AGENTS.md)：工程行为、职责边界、禁止事项与流程。
2. 已批准 ADR（本目录 `docs/adr/`）：架构/规则决策的唯一决策记录；历史 ADR 保留，不覆盖，冲突时按明确标注的替代范围解释。
3. `docs/烽火纪元美术与架构/` 下的 A/B/C 文档：目标总体架构、文明/玩法设计与地图设计的唯一目标基线；其中 `TARGET` 未实现内容不得写成 `CURRENT`。
4. P00–P15、美术/动画/VFX/音频/地图艺术规范：资产制作与验收规范；图像/提示词是概念与生产依据，不等于已存在运行时资产。
5. Schema、协议、内容/地图/测试实现规范：技术契约；当前代码与旧内容包按 `TRANSITIONAL/LEGACY` 标识解释。
6. [docs/STATUS.md](../STATUS.md)：当前实际基线、构建产物、设备状态、已执行验收与未完成项的唯一事实源。
7. `docs/archive/` 与根 `archive/`：历史追溯，不构成当前规范或发布门禁依据。

## 2. 状态枚举

- `TARGET`：已由项目负责人批准的目标决策，不等于已实现；禁止写成“已上线/已通过”。
- `CURRENT`：当前代码/产物已实现并有可核对证据的事实。
- `TRANSITIONAL`：为 P1 研发临时保留的过渡方案，目标迁移后需重新评估。
- `LEGACY`：为兼容、回归或历史证据保留，不作为新版正式基线或发布门禁。
- `UNSET`：尚未确认的参数/规则，禁止 Codex 自行转成正式默认值。
- `DEFERRED`：明确延后，未来需独立 ADR/负责人确认后再实现。
- `SUPERSEDED`：被新 ADR/规范取代；保留历史记录并标明替代范围，不删除。

## 3. 冲突与清理规则

- 发现旧蓝图、旧规范、A/B/C、提示词或实现文档冲突时，先登记 [CONFLICT_MATRIX](../烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)，再以新 ADR/新基线更新或追加 `SUPERSEDED/TRANSITIONAL/LEGACY` 标注；不静默删除历史。
- 旧完整文档归档到 `docs/archive/` 时保留文件并通过 `docs/archive/INDEX.md` 建立说明；归档文件不能作为新版验收依据。当前仍被 P1 运行时/测试直接引用的规范必须留在原位并标注状态，不得误归档。
- A/B/C 的版本号、标题、交叉引用、ID 示例、P1 范围、人数、资源、市场/农田、地形、服务器目标/过渡、热更新和过期描述必须与本 ADR 及 ADR-0015–0023 对齐；大幅结构清理记录在 [M0_CHANGE_REPORT](../烽火纪元美术与架构/audit/M0_CHANGE_REPORT.md)。
- `C6`（核心操作按钮常驻/禁止折叠抽屉）未获项目负责人单独确认：仅在 UNSET 台账登记，不修改旧 UI 规范、不生成生效 UI 改造任务、不建立生效 ADR-UI。
- 文档校验至少执行 Markdown 链接、归档路径、SHA256SUMS、字体/必要 Schema 引用检查、`git diff --check`；不通过时不得声称文档完成。图/Word/提示词纳入校验清单，Markdown 为编辑源，Word 版本需保持同步并说明生成方式。

## 4. 替代与验证

本 ADR 不修改游戏/内容/协议；它为 ADR-0015–0023、A/B/C、提示词和现行规范提供统一状态与引用语义。验证由 `tools/check_docs_links.py`、`tools/verify_sha256sums.py`、字体检查、归档/引用检索、Git 差异与 M0 报告共同完成。
