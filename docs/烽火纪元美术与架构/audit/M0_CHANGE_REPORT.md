# M0 架构治理变更报告

> 日期：2026-12-21
> 本轮开始基线：`HEAD == origin/main == a31f0335a7b7ac48f5db4f5f87cab68e564f8d4e`（工作区干净）。
> 范围：只改文档、ADR、索引、状态/日志、审计台账、文档校验和 Word 同步；不改游戏代码、测试行为、`core.base 0.2.1`、Catalog Hash、`simulation_version`、网络协议、AIProfile、阈值、美术或构建产物；未运行 `tools/ci.sh --full`。

## 1. 交付摘要

1. 建立 [ADR-0015–0024](../../adr/INDEX.md)：服务器目标与 P1 过渡、3V3/600 人口/800 实体与 4V4 Legacy、食物/黄金双资源与规则集隔离、20 文明/古埃及 P1、2.5D Blender 美术、平面新地图、离线编辑器、离线资源分包与在线更新延后、功能/确定性/非竞技统计、文档权威治理。
2. 更新 ADR 模板与历史 ADR 范围注：ADR-0004 补充离线/在线边界；ADR-0005/0012 的旧玩法/0.2.1 数值标 P1/LEGACY；ADR-0014 保留方案 C 并标明 4V4 背景部分被 ADR-0016 替代、20 Tick/1800 为 P1 过渡参数。
3. 新建四张审计台账：[DECISION_REGISTER.md](DECISION_REGISTER.md)、[CONFLICT_MATRIX.md](CONFLICT_MATRIX.md)、[ID_NAMING.md](ID_NAMING.md)、[UNSET_REGISTER.md](UNSET_REGISTER.md)。
4. 清理 A v1.5 / B v1.5 / C v1.2 的版本/断链/重复引用、P1 文明路线、3V3/4V4、食物/黄金/农田/市场/贸易马车、2.5D/Godot 4.8、地图与热更新冲突；A 的 89 个历史 H3 编号按当前 H2 章号重排，B 末尾通用章节改为 G1–G7 并清理重复引用；C6 仅登记 UNSET，不改旧 UI 规范。
5. 清理 P00–P15、生成器、合集、00 文档索引及 Word 同步边界；更新 AGENTS、旧蓝图、现行玩法/地图/内容/测试/美术/Studio/包规范状态头注和关键条款。
6. 更新 README、docs/INDEX、docs/STATUS、docs/PROJECT_LOG、docs/ENVIRONMENT、docs/BUILD_SIGNING；将 M0 前的蓝图 v1.4 原始快照归档到 `docs/archive/history/Fenghuo_Jiyuan_Technical_Blueprint_v1.4_pre_m0.md` 并登记 archive 索引；Word 由 Markdown 同步生成；更新 SHA256SUMS 覆盖全部 tracked 文档/Word/图片/提示词/校验脚本。

## 2. 已处置冲突（详见 CONFLICT_MATRIX）

- **服务器目标 vs 工程现实（D-01）**：Java 21/Netty/WSS/Protobuf/30 Tick/15 Hz 明确写为 TARGET；当前 P1 Godot Headless/ENet/20 Tick 标 TRANSITIONAL，P1 后单独立项迁移，不混写成已实现。
- **人数与容量（D-02）**：正式 3V3/6 人、600 总人口设计基线、800 实体仅压力档；旧 4V4/8 人实现/地图/测试/LAN 保留 LEGACY 回归，不再作为新版门禁/容量承诺。
- **双资源与旧经济（D-03/D-04）**：TARGET 仅食物/黄金；永久取消木材/石材经济与农田；主城贸易马车仅队友主城、1V1 无贸易、不依赖市场、参数 UNSET；传统市场兑换 LEGACY/市场其他用途 UNSET；旧 0.2.1 冻结不改，新规则集/内容包隔离。
- **文明路线与 ID（D-05/D-06）**：P1 古埃及单文明、单地图，P1 后四大核心文明，再分波 20 文明；`civ.warfire` 为历史原型/Legacy；规范 ID 为小写点分，旧 `CIV_*`/`cNN_*` 只做迁移/审阅键，不做全局替换。
- **美术与版本（D-07）**：2.5D Blender 预渲染为 TARGET，旧 `temperate_v1` 程序化矢量为 LEGACY/Development Fallback；P0 前需先出 Blender 环境报告并完成双验收；Godot 引用统一 4.8。
- **地图与编辑器（D-08/D-09）**：C v1.2 为新平面地图基线；六档正方形尺寸、统一地形倍率/通行、最短合法几何路径、双资源生态与森林/灌木隐蔽；旧地图/Schema/验证器 LEGACY；上传/审核/推荐/UGC 服务 DEFERRED；不强制公平评分/镜像/对称/等资源拒绝。
- **文档与校验（D-10–D-20）**：热更新改为离线分包/版本锁定 + 在线 DEFERRED；补 A/B/C 断链、伪文件名、重复引用、末尾标题层级、P00/P13/P14/生成器/合集版本与 ID；旧蓝图/规范加状态头注并保留有效工程合同；Markdown 为源、Word 同步、图片/提示词纳入 SHA 清单。
- **C6 UI（D-11/D-17）**：核心操作按钮常驻/禁止折叠抽屉未获单独确认，仅记录于 UNSET U01；不改旧 `MOBILE_RTS_INPUT_SPEC.md` 或 `UI_UX_DESIGN_SYSTEM.md`，不生成生效 UI 改造任务。

## 3. 主要改动文件

- ADR：`docs/adr/0015-*` … `0024-*`、`docs/adr/INDEX.md`、`docs/adr/ADR_TEMPLATE.md`，并更新 `0004/0005/0012/0014` 头部范围注。
- 目标基线及索引：`docs/烽火纪元美术与架构/01_*_v1.5.md/.docx`、`02_*_v1.5.md/.docx`、`03_*_v1.2.md/.docx`、`00_项目文档索引.md`、`模型图生成_提示词/` 相关说明、P00/P03/P13/P14/生成器/合集。
- 审计：`docs/烽火纪元美术与架构/audit/` 下 `CONFLICT_MATRIX.md`、`DECISION_REGISTER.md`、`ID_NAMING.md`、`UNSET_REGISTER.md`、`M0_CHANGE_REPORT.md`。
- 工程指南与规范：`AGENTS.md`、`Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`、`README.md`、`docs/INDEX.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`、`docs/ENVIRONMENT.md`、`docs/BUILD_SIGNING.md`，以及受影响的 `docs/gameplay/`、`docs/maps/`、`docs/content/`、`docs/testing/`、`docs/protocol/`、`docs/art/`、`docs/studio/`、`docs/pack/` 现行规范状态头注/关键条款。
- 校验：`tools/check_docs_links.py`（最小增加 HTML `<img src>` 本地路径检查）、`SHA256SUMS.txt`（全量 tracked 文件重新生成）。

## 4. 剩余 UNSET / DEFERRED（不伪造完成）

- **U01** C6 核心操作按钮常驻/禁止折叠抽屉：待负责人单独确认；旧 UI 规范保持原状。
- **U02–U05** 贸易马车全部参数、市场建筑其他用途、食物生态/再生、动物/鱼群迁徙繁殖参数、旧成本替代方式：UNSET。
- **U06–U07** 规则集/内容包/古埃及最终 ID、古埃及地图名称/尺寸/布局与完整资产清单：UNSET。
- **U08–U13** 森林/灌木隐蔽与远程/暴露细则、默认森林通行、地图尺寸↔模式最终匹配、碰撞/排队/避让、上传/审核/推荐标准与 UGC：UNSET/DEFERRED。
- **U14–U18** Blender 环境/P0 美术参数、服务器压测/容量/迁移排期、3V3/600 人口分配与特殊角色计数、旧 balance 工具迁移清单、最终美术帧数/回退切换：UNSET/DEFERRED。
- 未执行：任何新玩法/新美术/Java 迁移/新地图 Schema/在线更新实现，以及真实设备/人工验收；本轮不把目标文档或自动化状态写成已实现/真机通过。

## 5. 校验结果

- 证据根目录：本机 `~/.warfire/smoke/m0-architecture-governance-20261221/logs/`。
- Markdown 链接/本地图片：`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=115 links=690 images=22`（脚本最小适配了 HTML `<img src>` 本地路径检查；日志 `docs-links-final.log`）。
- 字体子集：`python3 tools/build_ui_font_subset.py --check` → `FONT CHECK PASSED: 622 chars, 156856 bytes, sha256=95714640846c686b38a19ce0fabc0b7f78d149fd86859955b49b3daaa3291bb0`（本轮未改 UI 文案/字体）。
- Schema/模板：`.venv/bin/python tools/validate_content_templates.py` → `SCHEMA VALIDATION PASSED: 22 schemas, 16 templates, 5 negative cases`。
- 内容包/引用：`.venv/bin/python tools/validate_content_pack.py game/godot/data/content_packs/core.base` → `CONTENT PACK VALIDATION PASSED`；`check_runtime_content_hash.py` → Catalog Hash 仍为 `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`。
- `git diff --check`：通过（最终提交前复查）。
- `tools/ci.sh` 快速门禁：`CI QUICK PASSED`（未运行 `tools/ci.sh --full`；最终日志 `~/.warfire/smoke/m0-architecture-governance-20261221/logs/ci-quick-final.log`，包含内容包重建/无漂移、Schema、预算、字体、音频探针、Godot 测试与 AI smoke）。
- Word 同步：以 Markdown 为源重新生成 `01_*_v1.5.docx`（86,383 bytes）、`02_*_v1.5.docx`（34,530,567 bytes）、`03_*_v1.2.docx`（45,179 bytes），保留标题、表格与本地引用图片；Word 与 Markdown 均纳入 SHA 清单。生成工具为临时脚本，未写入仓库。
- `SHA256SUMS.txt`：按全部 `git ls-files`（除自身）重新生成 689 项；`python3 tools/verify_sha256sums.py` → `SHA256SUMS_OK files=689 tracked-coverage=complete`（日志 `sha256sums.log`）。

## 6. 提交记录

- 主治理提交：`855091e46ea16e1b3b6d5fa00fa9f8e640f75f2d`（`docs: 完成 M0 架构治理并建立 ADR-0015 至 ADR-0024`）。
- 本报告与 `SHA256SUMS.txt` 的提交哈希回填位于紧随其后的 docs 收口提交；最终 `HEAD == origin/main`、工作区干净与 SHA 校验在推送前复查。
- 本报告为最终 HEAD 中的交付入口；本轮开始基线 `a31f0335a7b7ac48f5db4f5f87cab68e564f8d4e` 保留在上方。
