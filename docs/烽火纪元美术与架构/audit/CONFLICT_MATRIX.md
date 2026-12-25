# M0 冲突矩阵

> 日期：2026-12-21
> 盘点范围：仓库实际状态、`docs/` 现行规范、`docs/adr/` 0001–0014、根目录旧蓝图、`docs/烽火纪元美术与架构/` A/B/C、P00–P15 与生成器、README/AGENTS/INDEX/STATUS/PROJECT_LOG、后端/Godot 实际版本与内容包。
> 本矩阵记录“发现 → 处置 → 关联决策”；历史文档保留，不在归档中倒改历史事实。状态标签见 [DECISION_REGISTER.md](DECISION_REGISTER.md)。

## 1. 盘点基线（实际仓库事实）

| 检查项 | 2026-12-21 盘点结果 | 结论 |
|---|---|---|
| Git 基线 | 本轮开始时 `HEAD == origin/main == a31f0335a7b7ac48f5db4f5f87cab68e564f8d4e`，工作区干净；M0 仅文档/治理提交 | 历史不改写，M0 另提交 |
| Godot | 仓库/导出目标为 Godot 4.8；旧文档仍出现 4.6 引用 | A 文档与引用需同步到 4.8（D-06） |
| 当前联机实现 | Godot Headless 权威模拟 + Spring Boot 控制面 + ENet/UDP + 20 Tick/s + 4V4 Legacy；当前后端不是目标 Java 21/Netty/WSS/Protobuf 实现 | 标 `TRANSITIONAL/LEGACY`，目标另列（D-01） |
| 内容包 | 现有 `core.base 0.2.1` 冻结；实际仍是旧资源/经济/地图数据 | 标 Legacy；新规则集单独立项（D-03/D-04） |
| 当前 ADR | `docs/adr/0001`–`0014` + 模板，无 ADR 索引 | 新增 0015–0024 与 `docs/adr/INDEX.md`（D-15） |
| A/B/C 现状 | A v1.5、B v1.5、C v1.2 已存在，但存在版本引用、断链、重复标题/正文、P1 四文明/古埃及冲突、旧三资源/市场/农田/地形特权、热更新与过渡混写、Godot 4.6 链接 | 定向清理并同步 Word（D-06/D-07/D-08/D-09/D-10/D-11/D-12） |
| 提示词包 | P00/P13/P14/生成器/合集存在 A v1.4、旧 `CIV_*` ID、旧 B 冲突引用、P13 缺环境报告顺序 | 清理版本、ID、引用、状态（D-12/D-13） |
| 文档校验 | `check_docs_links.py` 递归扫描 docs；旧 `SHA256SUMS.txt` 尚未覆盖新增新版文档（待 M0 全量更新） | M0 执行链接/SHA/字体/差异校验（D-16） |
| 当前旧规范 | 旧蓝图、GAMEPLAY、MAP_DATA、QUALITY_GATES、REGRESSION_TESTS、内容/美术/Studio/包文档仍有旧 4V4/三资源/热更新/胜率/三档地图表述 | 保留有效工程合同，冲突条款标 `SUPERSEDED/TRANSITIONAL/LEGACY`（D-14） |
| C6 UI | 本轮未确认“核心操作按钮常驻/禁止折叠抽屉”；旧 UI 规范存在但不变更 | 仅登记 UNSET（D-17） |

## 2. 冲突与处置明细

| 冲突 ID | 域 | 涉及文件/章节（稳定定位） | 冲突/风险描述 | 处置状态 | 处置与关联 ADR |
|---|---|---|---|---|---|
| D-01 | C1 服务器目标 vs 当前实现 | [旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) 总体架构/第14章；[A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §06/§28–29/§35/§39；[GAME_PROTOCOL](../../protocol/GAME_PROTOCOL.md) 头部；[ENVIRONMENT](../../ENVIRONMENT.md) | 旧文把 Java/Netty/WSS/30 Tick 与 Godot Headless/ENet/20 Tick 混写成现行；目标 Java/WSS/Protobuf 尚未实现；P1 仍临时保留旧栈 | 已处置：目标与过渡分层 | [ADR-0015](../../adr/0015-server-target-and-p1-transition.md)；A §06/§39；旧规范/蓝图头注；当前实际以 [STATUS](../../STATUS.md) 为准 |
| D-02 | C2 3V3 vs 4V4、600 人口 vs 800 实体 | [旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) §游戏基线/发布门禁；[GAMEPLAY_SPEC](../../gameplay/GAMEPLAY_SPEC.md) §1–2/§10；[QUALITY_GATES](../../testing/QUALITY_GATES.md) 发布项；[P3_4V4_NETWORK](../../archive/acceptance/P3_4V4_NETWORK.md) 历史；A 表格 | 4V4/8 人被写成核心目标、发布门禁/容量承诺；800 实体与 800 人口混用；3V3 标准与 600 总人口、每玩家分配 UNSET 不一致 | 已处置：Legacy 明确 | [ADR-0016](../../adr/0016-3v3-standard-and-4v4-legacy.md)；旧 4V4 保留历史/回归；规范加状态注；A 表格修正 |
| D-03 | C3 三资源 vs 食物/黄金双资源 | [旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) 内容/玩法基线；[GAMEPLAY_SPEC](../../gameplay/GAMEPLAY_SPEC.md) 资源表/验收；[MAP_DATA_SPEC](../../maps/MAP_DATA_SPEC.md) 资源节点；[A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §18/§39；[B](../02_20大文明阵营详细设计方案_v1.5.md) §3.3/继承矩阵 | 旧 0.2.1 食物/木材/黄金与新版食物/黄金并存；A/B 有“评估第三资源”或旧成本折算风险 | 已处置：旧 0.2.1 Legacy，新规则集独立 | [ADR-0017](../../adr/0017-dual-resource-economy-and-ruleset-isolation.md)；[CONTENT_VERSIONING](../../content/CONTENT_VERSIONING.md)；A/B/C 与旧规范状态注 |
| D-04 | C3 农田停用、市场兑换与主城贸易马车 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §18/§27.5；[B](../02_20大文明阵营详细设计方案_v1.5.md) §3.2/§3A.6–3A.7 及各文明市场/农田；旧蓝图；[GAMEPLAY_SPEC](../../gameplay/GAMEPLAY_SPEC.md) | 旧文存在农田产量/成本、市场资源兑换/交易手续费/贸易加成；主城贸易马车仅队友主城且参数 UNSET；不能删文明专属建筑，也不能把旧木石成本等量换黄金 | 已处置：农田/传统市场 Legacy，马车仅保留确认边界与 UNSET 台账 | [ADR-0017](../../adr/0017-dual-resource-economy-and-ruleset-isolation.md)；A/B 明确注；[UNSET_REGISTER](UNSET_REGISTER.md) U03/U04/U05 |
| D-05 | C4 P1 四文明/埃及或玛雅 vs 古埃及单文明 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §03/§35/§39；[B](../02_20大文明阵营详细设计方案_v1.5.md) §2.1/§3A.1/结语；[旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) 附录 A | 旧文把 P1 写成四文明或先做埃及/玛雅，与已确认 P1=古埃及单文明单地图、P1 后四大核心文明冲突 | 已处置：统一路线 | [ADR-0018](../../adr/0018-civilization-rollout-and-egypt-p1.md)；A/B 定向修正；`civ.warfire` 保留 Legacy |
| D-06 | C4/C8 文明与资源 ID 不一致 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) 示例；[B](../02_20大文明阵营详细设计方案_v1.5.md) 20 个 `CIV_*`、`c01_uXX` 等候选；P00/生成器；[ASSET_SPECIFICATION](../../art/ASSET_SPECIFICATION.md) | `CIV_EGYPT`、`egypt`、`civ_egypt`、`civ.egypt` 混用；旧 `c01_*` 作为审阅键未明确不是正式 ID；不能全局字符串替换旧 0.2.1 | 已处置：规范 ID + 迁移映射 | [ID_NAMING.md](ID_NAMING.md)；[ADR-0018](../../adr/0018-civilization-rollout-and-egypt-p1.md)；B 规则/示例标规范 ID；旧数据不动 |
| D-07 | C5 旧矢量 vs 2.5D、Godot 4.6 vs 4.8 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §28 参考链接；P00/P14/生成器；[ART_DIRECTION](../../art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES](../../art/MAP_ART_GUIDELINES.md)、[ASSET_SPECIFICATION](../../art/ASSET_SPECIFICATION.md) | A 处仍有 Godot 4.6 链接；旧文可能把程序化矢量当正式主线；P0 前不得批量生产 | 已处置：4.8/2.5D 目标与旧矢量 Legacy 回退标注 | [ADR-0019](../../adr/0019-2p5d-blender-art-pipeline.md)；A 链接改 4.8；旧艺术规范头注 + Legacy 说明；P13 加环境报告顺序 |
| D-08 | C7 旧地图 vs 新平面地图/六档尺寸/生态/隐蔽 | [旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) 地图章节；[MAP_DATA_SPEC](../../maps/MAP_DATA_SPEC.md)；[MAP_EDITOR_SPEC](../../archive/studio/MAP_EDITOR_SPEC.md)；[VISIBILITY_SPEC](../../gameplay/VISIBILITY_SPEC.md)；[C](../03_地图与地形系统详细设计方案_v1.2.md) | 旧地图 Schema/48×48/64×64 与任意尺寸、三资源、旧公平性规则并存；C 文写“上传/服务器检查”像当前已实现；隐蔽/生态细则未定 | 已处置：旧地图 Legacy，新基线 TARGET；上传/审查 DEFERRED；细则 UNSET | [ADR-0020](../../adr/0020-planar-map-and-v2-map-baseline.md)、[ADR-0021](../../adr/0021-offline-map-editor-and-validation.md)；C 清理；旧地图/编辑器/可见性规范头注；[UNSET_REGISTER](UNSET_REGISTER.md) U08–U13 |
| D-09 | C7/C8 B 文档地形特权、市场/农田、重复引用与标题 | [B](../02_20大文明阵营详细设计方案_v1.5.md) 各文明 §03/§06/§07/§10/§11/§13 与末尾通用章节 | B 仍有沙漠视野/沙地移速、丛林视野、高地防御、草原行军等文明地形特权旧句；市场兑换/贸易手续费/`+5%` 未标 Legacy；文首/文明节重复文件名、孤立版本行、末尾 `##5`–`##11` 与 `##01–20` 编号冲突 | 已处置：清理与状态注；未确认数值不改正式配置 | [ADR-0017](../../adr/0017-dual-resource-economy-and-ruleset-isolation.md)、[ADR-0020](../../adr/0020-planar-map-and-v2-map-baseline.md)、[ADR-0024](../../adr/0024-document-authority-and-status-governance.md)；B 定向改动见 M0 报告 |
| D-10 | C1/C3/C9 A 文档热更新/离线分包冲突 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §33/§35/§36/§39 | A §33 把在线下载/热更新写成已授权当前能力，与 AGENTS §3.4/ADR-0004/C9 冲突；P4 路线也写资源热更新 | 已处置：改为离线分包/版本锁定，在线下载与更新 DEFERRED | [ADR-0022](../../adr/0022-offline-content-packs-and-version-locking.md)、[ADR-0004](../../adr/0004-content-delivery-and-security.md)；A §33/§35/§36/§39 清理 |
| D-11 | C8 A 文档的 C6 按钮常驻/强制表述 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §03/§25/§39；[MOBILE_RTS_INPUT_SPEC](../../gameplay/MOBILE_RTS_INPUT_SPEC.md) | A 把“常驻显示、禁止折叠抽屉”写成用户已确认/强制；本轮没有该确认，旧 UI 规范不应被擅自修改 | 已处置：仅标 UNSET，不改旧 UI 规范、不生成 UI 任务 | [UNSET_REGISTER](UNSET_REGISTER.md) U01；[ADR-0024](../../adr/0024-document-authority-and-status-governance.md) §3；A 加 UNSET 注，旧 UI 规范保持原状 |
| D-12 | C8 文档引用断链、文件名粘连、重复段落和旧版本残留 | [A](../01_游戏总体架构与核心系统设计方案_v1.5.md) §02/§40；[B](../02_20大文明阵营详细设计方案_v1.5.md) 文首/文明节/§3A.12/末尾；[00 索引](../00_项目文档索引.md)；P00/P14/生成器/合集；[docs/INDEX](../../INDEX.md) | A 文首/§02 粘连伪文件名和重复 B/C 引用；B 引用 A v1.4、重复 C 文件名、20 次重复“见 C 第27章”；索引仍写 v1.4；P00/P14 v1.4；生成器 v1.4；B 末尾章节编号冲突 | 已处置：清理版本、伪文件名、重复引用、索引与提示词引用；Word 同步 | 本轮 M0 清理；[ADR-0024](../../adr/0024-document-authority-and-status-governance.md)；见 [M0_CHANGE_REPORT](M0_CHANGE_REPORT.md) |
| D-13 | C8 提示词/概念图与正式资产边界 | [00 使用说明](../模型图生成_提示词/00_使用说明.md)、P00–P15、[美术资产提示词生成器](../模型图生成_提示词/美术资产提示词生成器_v1.0.md)、图集图鉴 | 提示词未统一标 A v1.5/当前 Godot 4.8；生成器仍含旧 `CIV_*` 和 v1.4；概念图可能被误当运行时正式资产；P13 未强制先做 Blender 环境检查 | 已处置：版本/ID/状态与 P13 顺序清理 | [ADR-0018](../../adr/0018-civilization-rollout-and-egypt-p1.md)、[ADR-0019](../../adr/0019-2p5d-blender-art-pipeline.md)；P00/P13/P14/生成器/合集/使用说明更新 |
| D-14 | C10 测试/平衡/发布门禁中的胜率与旧 4V4 | [GAMEPLAY_SPEC](../../gameplay/GAMEPLAY_SPEC.md) §11；[ENTITY_EDITOR_SPEC](../../archive/studio/ENTITY_EDITOR_SPEC.md)；[旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) 发布项；[QUALITY_GATES](../../testing/QUALITY_GATES.md)、[REGRESSION_TESTS](../../testing/REGRESSION_TESTS.md) | 旧文将 AI 对战胜率用于平衡或把 4V4 写进发布门禁，与 C10 不建设竞技胜率/强度统计冲突；功能/DPS/经济账本/确定性/性能/漏洞必须保留 | 已处置：正式统计退出，测试契约保留；旧 4V4 只作 Legacy 回归 | [ADR-0023](../../adr/0023-testing-determinism-and-non-competitive-analytics.md)；GAMEPLAY/ENTITY/QUALITY/REGRESSION/旧蓝图加状态与措辞修正 |
| D-15 | C8 ADR 编号、模板与 ADR-0014 替代 | [docs/adr/](../../adr/)、[ADR_TEMPLATE](../../adr/ADR_TEMPLATE.md)、[ADR-0014](../../adr/0014-disconnect-timeout-policy.md) | 现有 ADR 到 0014、无索引、模板缺状态枚举/替代字段；ADR-0014 保留 4V4 背景，需要精确部分替代而非删除 | 已处置：新增 0015–0024、索引、模板；0014/0004/0005/0012 头部加范围注 | [ADR-0024](../../adr/0024-document-authority-and-status-governance.md) 与 [ADR 索引](../../adr/INDEX.md) |
| D-16 | C8 文档校验与 SHA 覆盖 | [tools/check_docs_links.py](../../../tools/check_docs_links.py)、[tools/verify_sha256sums.py](../../../tools/verify_sha256sums.py)、`SHA256SUMS.txt` | 旧 SHA 清单未覆盖新增 A/B/C、提示词、Word、图片、audit/ADR；链接脚本不检查 HTML `<img src>`；不能伪造文档校验通过 | 已处置：最小适配 HTML 图片本地路径检查；更新全量 tracked 清单并实跑 | M0 校验日志；[M0_CHANGE_REPORT](M0_CHANGE_REPORT.md) §5 |
| D-17 | C6 UI 按钮常驻未确认 | [MOBILE_RTS_INPUT_SPEC](../../gameplay/MOBILE_RTS_INPUT_SPEC.md)、[UI_UX_DESIGN_SYSTEM](../../art/UI_UX_DESIGN_SYSTEM.md)、[UNSET_REGISTER](UNSET_REGISTER.md) | 本轮没有 C6 单独批准；不得把 A 文档的强制句或旧 UI 规范当成已批准改造 | 已处置：仅 UNSET 登记 | U01；[ADR-0024](../../adr/0024-document-authority-and-status-governance.md) §3；不建立生效 ADR-UI |
| D-18 | C8 旧蓝图/现行规范的有效条款与归档边界 | [旧蓝图](../../../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md)、[docs/archive/INDEX](../../archive/INDEX.md)、旧 `docs` 规范 | 不能把仍被 P1 使用的规范误归档；旧蓝图仍含有效数据库/安全/工具契约；旧 4V4/三资源/20 Tick/热更新/胜率条款必须标替代状态 | 已处置：保留原位+状态头注/逐条交叉引用；归档索引保持现行边界；历史文件不删除 | [ADR-0024](../../adr/0024-document-authority-and-status-governance.md)；旧蓝图与现行规范头注；[M0_CHANGE_REPORT](M0_CHANGE_REPORT.md) |
| D-19 | C8 状态/日志与当前代码基线 | [docs/STATUS](../../STATUS.md)、[docs/PROJECT_LOG](../../PROJECT_LOG.md)、[README](../../../README.md)、[docs/INDEX](../../INDEX.md) | STATUS 可能把最新代码提交、文档提交、目标决策/设备状态混在一起；README/INDEX 仍以旧蓝图为主入口；本项目 M0 不改代码但需说明目标与当前差异 | 已处置：目标/当前分层；STATUS 保留代码事实并指向 M0 报告；README/INDEX/PROJECT_LOG 加治理入口 | [ADR-0024](../../adr/0024-document-authority-and-status-governance.md)；见本轮更新 |
| D-20 | C8 Word/图片/提示词校验与同步 | A/B/C `.docx`、`images/02/media/*.jpg`、`模型图生成_提示词/*` | docx 与 Markdown 独立副本，旧稿可能不同步；图片/提示词不在旧 SHA 清单；不可只改 Markdown | 已处置：Markdown 为编辑源，重新生成 A/B/C docx（保留本地图片/表格结构）；所有 tracked 文件纳入 SHA 清单 | 见 [M0_CHANGE_REPORT](M0_CHANGE_REPORT.md) §3/§5；`verify_sha256sums.py` |

## 3. 处置原则

1. **不再制造第二套生效规则**：A/B/C + ADR 是目标基线；旧蓝图/旧规范只保留为 P1 过渡、Legacy 或历史证据，冲突处标注 `SUPERSEDED/TRANSITIONAL/LEGACY`，不静默覆盖。
2. **确认规则只落已批准内容**：C6 仅登记 UNSET；贸易马车/生态/隐蔽/性能/碰撞/上传审核/ID 细节不自行补值。
3. **历史不删除**：ADR-0014 的方案 C 继续有效，4V4 背景仅部分替代；旧 0.2.1、旧地图、旧矢量资产、旧回放和旧证据保留版本与哈希。
4. **实现不等于文档**：`TARGET` 架构、古埃及、双资源、新地图、2.5D 美术均不等于当前已实现；当前事实以 `docs/STATUS.md` 和可复现证据为准。
5. **完成判定**：本矩阵每条冲突均有状态与落点；M0 报告记录实际校验结果，未执行项明确标注，不写伪造通过。
