# 项目负责人决策登记（DECISIONS）

> 更新时间：2026-12-22（GOV-002 追加 U-D1（M1B-R3-E）=C/REWORK、U-D6 `art_assets/**` 负责人只读永久规则、U-D7 M1B-R4 建模优先计划）
> 本文件只登记项目负责人明确给出的决定与事实口径；执行者不得更改、弱化或自行解释。决策编号 `U-D*` 为项目负责人决策序列。
> 如后续出现新的负责人决策，按编号追加并注明日期、上下文与影响范围；历史决定不删除，如需替代以新编号显式标注“替代 U-Dx 的……部分”。

## 1. 决策清单

| 编号 | 日期 | 决策 | 内容与影响范围 | 状态/落地位置 |
|---|---|---|---|---|
| U-D1 | 2026-12-22 | **A**：M1B-R2 仅接受为“技术样张”，视觉方向不批准 | 必须纠正错误视角方向（D-007：N 当前朝向相机、整组方向反向 180°），并按 A/B/C、`docs/art/ART_DIRECTION.md`、P00–P15 重新构造 P0 模型与交付视图（D-008）；M1B-R2 技术收口结论（D-002/D-005 等）保持有效，不回滚 | [TASK_BOARD.md](TASK_BOARD.md) M1B-R3-A/B/C/D、[DEFECT_REGISTER.md](DEFECT_REGISTER.md) D-007/D-008、[REVIEW_LOG.md](REVIEW_LOG.md) U-D1=A 行；M1B-R3 尚未执行 |
| U-D2 | 2026-12-22 | **暂缓（DEFERRED）**：`art_assets` 参考图存储 / README / 元数据 / LFS 暂不处理 | 登记为 DEFERRED（D-004）；不得修改 `art_assets/**`，不得配置 Git LFS；待负责人后续另立任务解除 | [TASK_BOARD.md](TASK_BOARD.md) BL-006、[DEFECT_REGISTER.md](DEFECT_REGISTER.md) D-004；本轮未触碰 `art_assets/**` |
| U-D3 | 2026-12-22 | **建立** `docs/management/` 任务板、缺陷台账、评审记录、决策记录 | 作为 GOV-001（Phase A）完成；记录状态机与权威关系、U-D1=A 等决定；台账交付标 IN_REVIEW，验证关闭由负责人/独立复核填写 | `docs/management/README.md`、`TASK_BOARD.md`、`DEFECT_REGISTER.md`、`REVIEW_LOG.md`、`DECISIONS.md`（本批） |
| U-D4 | 2026-12-22 | **同意**：允许评估并隔离安装经审查、固定版本的 Blender MCP 做 10 项验证 | 仅本机回环（127.0.0.1）、可卸载、不污染全局 Blender/Python 环境、不挂全局 PATH/自启；工具安装仅允许仓外隔离目录（如 `~/.warfire/env/`），记录版本/来源/授权/哈希/卸载方法；B 批次（BLD-CAP-02）授权，本批不执行 | [TASK_BOARD.md](TASK_BOARD.md) BLD-CAP-02 IN_REVIEW；已评估 2 候选并隔离验证 `rust-blender-mcp` 0.6.0（10/10 PASS）后卸载，无残留/无全局安装 |
| U-D5 | 2026-12-22 | **同意**：允许使用 Agent 多模态读图做 AI 视觉检查，并允许本地开源 Image-to-3D 工具/模型做可行性验证 | 仅本地执行、不上传项目素材/渲染图/参考图/提示词；输出不作为正式资产/不提交二进制；记录项目/版本/license/权重许可/体积/耗时/限制；BLD-CAP-03 授权，本批不执行 | [TASK_BOARD.md](TASK_BOARD.md) BLD-CAP-03 IN_REVIEW；AI 视觉闭环 2 轮 CAP 沙盒 + TripoSR 隔离验证（仅技术可行性/不作正式资产）后已卸载，无上传/无二进制/无全局安装 |
| U-D1（M1B-R3-E） | 2026-12-22 | **C / REWORK**：M1B-R3-E 视觉结论不通过 | 模型总体改善很多，但与 `docs/烽火纪元美术与架构` 定义的模型、视觉风格、细节仍有很大差距 → P0 视觉不通过，保持 IN_REVIEW/REWORK；不冻结风格、不批量生产、不进入 P1；技术复核通过：Validator 291/291、12 截图（6 clean+6 annotated）复现一致、D-015/D-016 修复、19 负向夹具；D-007/D-015/D-016 技术关闭，D-009/D-011/D-012/D-013/D-014 技术复核通过待负责人确认关闭，D-008 转 REWORK（美术质量迭代，保持 IN_REVIEW），D-010 ACCEPTED，D-004 DEFERRED（U-D2） | [TASK_BOARD.md](TASK_BOARD.md) M1B-R3-E REWORK、M1B-R4-A/B/C/D、[DEFECT_REGISTER.md](DEFECT_REGISTER.md)、[REVIEW_LOG.md](REVIEW_LOG.md) U-D1（M1B-R3-E）复核行、[STATUS.md](../STATUS.md) |
| U-D6 | 2026-12-22 | **永久规则**：`art_assets/**` 为项目负责人只读区 | `art_assets/**` 为项目负责人参考图库，由负责人自行提交；执行者永久只读，不得修改/删除/暂存/提交/stash/checkout/还原/备份/临时恢复；校验用 HEAD 树/临时 worktree，不得为跑校验动 `art_assets/**`；工作区含负责人未提交 `art_assets/**` 改动属正常，不纳入执行者提交 | [README.md](README.md) §3.1、[TASK_BOARD.md](TASK_BOARD.md) GOV-002、[STATUS.md](../STATUS.md)、[PROJECT_LOG.md](../PROJECT_LOG.md) GOV-002 |
| U-D7 | 2026-12-22 | **同意（建模优先）**：下一阶段以高保真建模为第一优先级（M1B-R4 系列） | 针对 D-008 根因（primitive/cone/ico + Voxel Remesh + 纯程序化噪点、约 36k 三角、0 个 Image Texture 节点）升级为高保真建模+材质+烘焙管线；R4-A 先做古埃及 Age I 村民与共享 Style/Modeling Kit 样板；R4-B/C/D 待负责人另行发布任务书（当前 PLANNED）；参考图只作参考，最终以 docs 刻画与风格为准；不得据此宣称视觉通过/冻结风格/批量生产 | [TASK_BOARD.md](TASK_BOARD.md) M1B-R4-A/B/C/D、[DEFECT_REGISTER.md](DEFECT_REGISTER.md) D-008 |
| 真机连接事实（DEV-BASELINE 口径） | 2026-12-22 | 当前连接 OPPO PFVM10（adb `ONUCBAGQTWQGGIJB`）与 iPhone 11（UDID `00008030-0009203A263B402E`）；Xiaomi `e0ca50c3` 本轮未连接 | 只做已有包现状核验（OPPO 检查/安装/启动现有 `uiux-third-batch1-20261218-005702/Warfire.apk`；iPhone 确认设备与现有 `uiux-third-batch1-local-20261218-012846/Warfire.ipa` 状态）；**不重新打包、不改签名、不清空用户数据**；不写成产品级 QA 通过 | 核验已完成（DEV-BASELINE，IN_REVIEW 待复核）：结果写入 [STATUS.md](../STATUS.md) §2/§3/§5、[TASK_BOARD.md](TASK_BOARD.md) DEV-BASELINE、[PROJECT_LOG.md](../PROJECT_LOG.md) 与 `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md` |

## 2. 固定边界（非决策，来自任务总览，执行者不得违反）

- 禁止修改：`game/**`、所有产品/权威代码、`core.base 0.2.1`、Catalog Hash、`simulation_version`、Schema、协议、正式地图/资源、AIProfile、`docs/adr/**`、`docs/烽火纪元美术与架构/**`、`docs/art/**`、`art_assets/**`、`temperate_v1`、`.gitignore`、`.gitattributes`。
- 禁止提交任何二进制/`.blend`/PNG/Atlas/音频/模型权重；禁止全局安装软件或修改系统 Python/Blender 用户配置；禁止配置 Git LFS；禁止联网上传项目素材/渲染图/参考图/提示词；禁止运行 `tools/ci.sh --full`。
- 执行者不得把自身交付标 `VERIFIED`/`CLOSED`，不得宣称 P0 视觉验收通过、冻结最终风格或批量生产。
- 产品代码基线保持在 `0369aa87827779a92a21312ec803272aa37c8438`（本轮不改产品代码）；文档/治理基线以 `docs/STATUS.md` §1 与 `git log` 为准。

## 3. 未决/待负责人裁决事项（登记，不自行选边）

- 文档间冲突或 UNSET 解释（如 U14/U18 等）如在本批涉及，按 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md) 与 AGENTS 冲突处理规则记录，不擅自裁决；本批未发现需新增 ADR 的冲突。
- U-D1=A 的视觉验收标准分层（哪些方向/风格/视图算“通过”）由项目负责人在 M1B-R3 复核时给出，执行者不自定验收门槛。
