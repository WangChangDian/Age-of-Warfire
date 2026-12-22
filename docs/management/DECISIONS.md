# 项目负责人决策登记（DECISIONS）

> 更新时间：2026-12-23（GOV-003 追加 U-D1（M1B-R4-A）=C/REWORK、U-D8 制作角色分离与阶段门禁、U-D9 参考模型来源/许可记录；授权清理 21 处失效 `<img>` 引用）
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
| U-D1（M1B-R4-A） | 2026-12-23 | **C / REWORK**：M1B-R4-A 视觉复核不通过 | 项目负责人复核：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；P0 保持 REWORK/IN_REVIEW，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK 并转入 M1B-R4 造型试点；D-007/D-015/D-016 既有已复核关闭记录保留；D-009/D-011/D-012/D-013/D-014 保持“技术复核通过待负责人确认”；执行者不自行新写 VERIFIED/CLOSED | [REVIEW_LOG.md](REVIEW_LOG.md) M1B-R4-A 视觉复核行、[TASK_BOARD.md](TASK_BOARD.md) M1B-R4-A、[DEFECT_REGISTER.md](DEFECT_REGISTER.md) D-008、[STATUS.md](../STATUS.md)、[PROJECT_LOG.md](../PROJECT_LOG.md) GOV-003 |
| U-D8 | 2026-12-23 | **新角色与阶段门禁**：制作角色「首席美术技术总监」与独立美术审查分离 | 制作角色负责制作方向、技术方案与执行自检；独立美术审查由另一只只读代理 / OpenCode 监督者 / 项目负责人执行；制作代理不得自评 PASS 或关闭缺陷；每个后续阶段（人体基础网格、头部、服装、材质、绑定、动画、建筑、环境等）必须单独立项、单独证据、单独通过负责人/独立复核后再发下一阶段任务书；本轮（GOV-003 + ART-ROUTE-01）只执行路线门禁与模型评估，不开始上述阶段；未通过路线门禁前不得继续用 primitive/Subdivision/Voxel 拼接人体 | [README.md](README.md) §3.2、[TASK_BOARD.md](TASK_BOARD.md) ART-ROUTE-01 / R4-B1、[REVIEW_LOG.md](REVIEW_LOG.md) |
| U-D9 | 2026-12-23 | **负责人参考模型来源/许可记录** | `/Users/wangchangdian/Downloads/egypt_villager_trial/`：`egypt_villager.glb`（3,278,156 bytes，SHA-256 `282498381ebf6a734a713df94a742db27a4e6d4f06d7e32eda1052a9775a90bd`）及 `asset_spec.md`、`manifest.json`、`generate.py`、`import_to_blender.py`，为项目负责人自供、GPT 生成 trial；**来源/许可未正式声明**；仅内部评估、只读、不修改原件、不复制/提交入仓、不直接作为正式资产、不自动外传；参考模型只作参考，最终美术以 docs 为准 | ART-ROUTE-01 证据 `~/.warfire/smoke/art-route-gate-20261222/EVIDENCE.md`、[TASK_BOARD.md](TASK_BOARD.md) ART-ROUTE-01 / R4-B1、[DEFECT_REGISTER.md](DEFECT_REGISTER.md) D-008 |
| 真机连接事实（DEV-BASELINE 口径） | 2026-12-22 | 当前连接 OPPO PFVM10（adb `ONUCBAGQTWQGGIJB`）与 iPhone 11（UDID `00008030-0009203A263B402E`）；Xiaomi `e0ca50c3` 本轮未连接 | 只做已有包现状核验（OPPO 检查/安装/启动现有 `uiux-third-batch1-20261218-005702/Warfire.apk`；iPhone 确认设备与现有 `uiux-third-batch1-local-20261218-012846/Warfire.ipa` 状态）；**不重新打包、不改签名、不清空用户数据**；不写成产品级 QA 通过 | 核验已完成（DEV-BASELINE，IN_REVIEW 待复核）：结果写入 [STATUS.md](../STATUS.md) §2/§3/§5、[TASK_BOARD.md](TASK_BOARD.md) DEV-BASELINE、[PROJECT_LOG.md](../PROJECT_LOG.md) 与 `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md` |

## 2. 固定边界（非决策，来自任务总览，执行者不得违反）

- 禁止修改：`game/**`、所有产品/权威代码、`core.base 0.2.1`、Catalog Hash、`simulation_version`、Schema、协议、正式地图/资源、AIProfile、`docs/adr/**`、`docs/烽火纪元美术与架构/**`、`docs/art/**`、`art_assets/**`、`temperate_v1`、`.gitignore`、`.gitattributes`。**GOV-003 负责人明确授权例外**：仅允许清理 `docs/烽火纪元美术与架构/02_20大文明阵营详细设计方案_v1.5.md` 中 21 处指向已删除 `images/02/media/image1..21.jpg` 的失效 `<img>` 引用（不改任何正文规则/数值/文明设计，不恢复旧图，不改 `.docx` 二进制）；不改其他 A/B/C 文档与 `docs/art/**`。
- 禁止提交任何二进制/`.blend`/PNG/Atlas/音频/模型权重；禁止全局安装软件或修改系统 Python/Blender 用户配置；禁止配置 Git LFS；禁止联网上传项目素材/渲染图/参考图/提示词；禁止运行 `tools/ci.sh --full`。
- 执行者不得把自身交付标 `VERIFIED`/`CLOSED`，不得宣称 P0 视觉验收通过、冻结最终风格或批量生产。
- 产品代码基线保持在 `0369aa87827779a92a21312ec803272aa37c8438`（本轮不改产品代码）；文档/治理基线以 `docs/STATUS.md` §1 与 `git log` 为准。
- **权威设计依据**：A v1.5 + ADR-0019/0020 + `docs/art/*` + P00–P15；参考图与参考模型（含负责人自供 trial）仅作参考，最终美术以 `docs/烽火纪元美术与架构` 的刻画与风格为准。

## 3. 未决/待负责人裁决事项（登记，不自行选边）

- 文档间冲突或 UNSET 解释（如 U14/U18 等）如在本批涉及，按 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md) 与 AGENTS 冲突处理规则记录，不擅自裁决；本批未发现需新增 ADR 的冲突。
- U-D1=A 的视觉验收标准分层（哪些方向/风格/视图算“通过”）由项目负责人在 M1B-R3 复核时给出，执行者不自定验收门槛。
