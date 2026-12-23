# 独立复核记录（REVIEW_LOG）

> 更新时间：2026-12-23（GOV-004 登记 U-D10；DUAL-MCP-01 Phase 0 执行者交付：门禁评估 `PHASE0_PASS`，待独立复核）
> 约定：执行者自检、Validator 自动通过、`tools/ci.sh` 通过、AI 多模态辅助检查均**不等于**独立复核。独立复核由项目负责人或项目负责人指定的独立复核人填写；执行者只能填写“待复核”与已提供的自检结果，不得代填结论。
> 复核结论必须引用提交 SHA（或被复核工作区说明）、证据目录与关键证据文件；不复制长日志。

## 1. 历史复核记录

| 复核轮次 | 日期 | 被复核对象 | 复核结论（负责人/独立复核） | 遗留项/后续 |
|---|---|---|---|---|
| M1B 首轮 | 2026-12-21 | 提交 `0f3d8d3`（feat(art): 完成 M1B 古埃及 P0 美术与坐标技术原型）；旧证据 `~/.warfire/smoke/m1-p0-egypt-art-20261221/`（初版快照 `EVIDENCE_20261221_initial.md`，SHA-256 `2290cace8d4b568ae8350585f92e60afe036df8080f644d249b49ac936d34330`） | **不通过 / 需返工**：技术骨架可运行，但复核发现交付与校验缺口，登记 D-001（SHA256SUMS 覆盖）、D-002（高低档/队色硬编码与校验仅匹配固定日志）、D-003（交付缺项）、D-005（遮挡断言表述）等；视觉/结构需重做 | 进入 M1B-R 视觉重做；旧证据后续被覆盖（D-010） |
| M1B-R | 2026-12-22 | 提交 `88c3cc4`（增加部分模型参考图；同时纳入并行 480p 参考图工作流）；旧目录快照 `EVIDENCE_20261222_pre_final.md`、`EVIDENCE.md`（SHA-256 `8949a7b4610aef27873ed3442a7d685fb29edbe9cf17c13e6404e97aec2630e8`） | **需继续收口**：村民改为体素融合连续皮肤 + 16 骨骼平滑权重 + 分层服饰与工具，城镇中心重构层次并修复门旗 Mask 阴影污染；但证据与校验仍需收口（D-002/D-003/D-005/D-006 等），视觉方向尚未获批 | 进入 M1B-R2 证据与校验收口（`ac5579e`） |
| M1B-R2 技术收口 | 2026-12-22 | 提交 `ac5579edd8cf5350f4b2f0d324e8fabb1a3cfa71`；证据 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`（SHA-256 `fbda2feec10c0bb8f5189dfe7528c544b732e9884a12538eff692bc97036c9a0`） | **技术收口独立复核通过**：D-002/D-005 已关闭（真实 High/Low 图集加载、shader 队色与真实计算 `QUALITY_TIER_CHECK`；日志改为 sort-key 位置检查并注明非像素级遮挡断言）；Mask 阈值收紧（村民 0.03–0.10，实测 6.26%–9.95%；城镇中心 0.002–0.05，实测 1.32%）；6 clean + 5 annotated 真实 Godot 截图、Validator 105/105（含 5 个负向夹具）、参考图如实披露；`tools/ci.sh` 快速门禁通过（未跑 `--full`） | 技术样张成立；**不等于视觉通过**，转项目负责人视觉方向评审 |
| U-D1=A 视觉方向评审 | 2026-12-22 | M1B-R2 技术样张（同上提交与证据） | **项目负责人决定 U-D1=A：视觉方向不批准**。M1B-R2 仅接受为“技术样张”；须纠正错误视角方向（登记 D-007）并按 A/B/C、ART_DIRECTION、P00–P15 重新构造 P0 模型与交付视图（登记 D-008） | 进入 M1B-R3-A/B/C/D；D-002/D-005 等技术收口结论保持有效，不回滚；M1B-R3 交付仍标 IN_REVIEW，最终视觉通过由项目负责人决定 |
| GOV-001 + DEV-BASELINE | 2026-12-22（本轮） | GOV-001 `3468fca69a29f36962a09758e5c5d26097ac4f73`（`docs(management): 建立任务板、缺陷台账与评审记录`）+ DEV-BASELINE `252e8dfec5600d2515de4902b1a57f99d6e88dfb`（`docs(qa): 记录已连接真机基线状态`）；证据 `docs/management/*`、`~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`（SHA-256 `62a9c57d241e6698fa21261bd585918c2ce1b510c31a3a4b96d406c04230881f`） | **待复核（执行者交付 IN_REVIEW）**：建立 docs/management 台账并同步 ENVIRONMENT/STATUS/PROJECT_LOG/INDEX/SHA256SUMS（`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过）；OPPO PFVM10 已增量安装既有 `uiux-third-batch1-20261218-005702/Warfire.apk`（设备内 base.apk `24695bc6…0fd8` 一致）、COLD 启动成功并显示 Boot 大厅 v0.1.0，logcat 无 FATAL；iPhone 11 用既有 `uiux-third-batch1-local-20261218-012846/Warfire.ipa` 经 devicectl 安装/启动成功（0.1.0 (1)，截图 Boot 大厅 v0.1.0）；Xiaomi `e0ca50c3` 未连接如实记录；未改产品代码/内容包/ADR/UNSET/art_assets | 待项目负责人或独立复核确认后，由复核方在任务板/缺陷台账更新 VERIFIED/RESOLVED（D-009/D-011/D-012 目前 IN_REVIEW）；真机仅现状核验，不替代产品级 QA |

| M1B-R3-E 执行者交付（待复核） | 2026-12-22 | 本次提交 `fix(art): M1B-R3-E 修复地表自然过渡与视图收口`（HEAD 核对）；最终证据 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/EVIDENCE.md`（状态 IN_REVIEW） | **待项目负责人/独立复核**：修复 D-015（地表连接平滑过渡/水岸避让，无硬阶梯/水塘不侵入建筑与角色）、D-016（town_center_views_sheet 无 MISSING，preview_generation_report）；Validator v3 291/291、`test_art_pipeline` 19 负向、`tools/ci.sh` 快速门禁一次 PASS（未跑 --full）、verify_sha/check_docs_links/diff 通过；D-008 仍 IN_REVIEW 待负责人视觉验收 | 执行者按 `docs/management/README.md` 纠正：**D-011 之前被误写 CLOSED，现改回 IN_REVIEW**等待复核方/负责人确认后才能关闭；D-015/D-016 同样待复核；不宣称视觉通过/风格冻结 |
| M1B-R3-E 独立复核（GOV-002 登记） | 2026-12-22 | 提交 `f458af2`（`fix(art): M1B-R3-E 修复地表自然过渡与视图收口`）；最终证据 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/EVIDENCE.md`（SHA 以该目录 `EVIDENCE.md` 为准） | **技术复核通过 + 视觉结论 U-D1（M1B-R3-E）=C / REWORK**：Validator 291/291、12 张真实截图（6 clean + 6 annotated）复现一致、D-015/D-016 修复成立、19 个负向夹具均失败；**D-007、D-015、D-016 已验证通过并关闭**；**D-009、D-011、D-012、D-013、D-014 技术复核通过，待项目负责人确认关闭**；**D-008 转 REWORK（美术质量迭代，保持 IN_REVIEW）**；**D-010 ACCEPTED**；**D-004 DEFERRED（U-D2）**。视觉结论：模型总体改善很多，但与 docs 定义的模型/视觉风格/细节仍有很大差距 → P0 视觉不通过，保持 IN_REVIEW/REWORK，不冻结风格、不批量生产、不进入 P1 | 下一阶段以高保真建模为第一优先级（M1B-R4 系列；R4-A 村民高保真建模与材质样板先做，R4-B/C/D 任务书另行发布）；`art_assets/**` 永久只读（U-D6）；参考图只作参考，最终以 docs 刻画与风格为准 |
| M1B-R4-A 视觉复核（项目负责人，GOV-003 登记） | 2026-12-23 | 提交 `242c4957887d0b186ab89d131b564a00c879d9d5`（`feat(art): M1B-R4-A 高保真重做古埃及村民与材质样板`）；证据 `~/.warfire/smoke/m1b-r4a-villager-20261222/EVIDENCE.md`（SHA-256 `9b218bebad8a31a86843c6e56f68c983d5d79df4891abb40b4c579e1b8fd2792`） | **项目负责人复核结论 U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；P0 保持 REWORK/IN_REVIEW，不冻结风格、不批量生产、不进入 P1。执行者自检（Validator 308/308、Godot 6 clean + 6 annotated 等）不等于视觉通过 | 转入 M1B-R4 造型试点 / ART-ROUTE-01 人体路线门禁；D-008 保持 REWORK（转入 M1B-R4 造型试点）；D-007/D-015/D-016 既有已复核关闭记录保留；D-009/D-011/D-012/D-013/D-014 保持“技术复核通过待负责人确认”；执行者不自行新写 VERIFIED/CLOSED；后续阶段单独立项/证据/复核（U-D8） |
| ART-ROUTE-01 路线门禁（执行者评估，待独立复核） | 2026-12-23 | 输入 `/Users/wangchangdian/Downloads/egypt_villager_trial/egypt_villager.glb`（SHA-256 `282498381ebf6a734a713df94a742db27a4e6d4f06d7e32eda1052a9775a90bd`，3,278,156 bytes；负责人自供 GPT 生成 trial，来源/许可未正式声明、只读）；证据 `~/.warfire/smoke/art-route-gate-20261222/`（`ROUTE_GATE.md` SHA-256 `f3cf1eee0d82fc005d5d006d39877eacac45c1719741ac97e40c2958d470a8c4`、`EVIDENCE.md` SHA-256 `679de9a9c4515be0f489b272a9cb1e91b198e17259a7a0bf71eda6d2eac833bc`、`evidence/route_gate.json` SHA-256 `78fa8a3d7a4560222679595528bfe4f08c3b9cb703e3cd2cef2f449d3b0f8afd`、`evidence/topology_probe.json`、`renders/` 30 张、`comparison/` 9 张） | **执行者技术评估（待 OpenCode / 项目负责人独立复核）：路线门禁三选一结论 = `REFERENCE_ONLY`；阶段门禁状态 = `BLOCKED`**。Blender 5.3.1 实际导入（与 manifest 完全一致）：57 mesh 对象（+1 Empty 根，共 58 对象）/ 99,920 顶点 / 199,056 三角面 / 57 常量 PBR 材质（0 Image Texture 节点）/ 0 UV / 0 图像贴图 / 0 armature·骨骼·vertex groups·蒙皮·actions·动画 / 0 修改器；`body_skin` 为 marching-cubes 单闭包 79,146 顶点、158,288 三角面（3 个 ≤1e-12、64 个 <1e-10 m² 退化面；边长 median 0.00613 m / max 0.01036 m；无关节环线）；P0 相机/光照/AgX 实际目检：约 1.81 m 但为“健美壮汉/雪人泥塑”体块、无锁骨/胸骨/肩胛/肌腱等解剖标志；蛋形头无耳/眼睑/下颌，球状眼+圆柱眉/嘴、hair 球半埋呈两块黑斑；手为连指桨块无五指、脚无脚趾；`linen_wrap` 单层开口裙片（256 边界边）渲染穿插透光、环带开口（192 边界边×2）、笼架篮悬空、棒+圆柱工具；仅可作体块/肌肉分布/参考身高参考，**不可作为基础网格继续建模**；对照 A v1.5 §09–14、B §03/§3A.3/古埃及 §02/04/07、ART_DIRECTION、ASSET_SPECIFICATION、P00/P01/P12/P15 门槛逐项不通过（详见 `ROUTE_GATE.md` §6） | 立即停止：不继续用 primitive/Subdivision/Voxel 拼接人体，不启动 R4-B1（A-Pose 中性 Clay 人体基线）及头部/服装/材质/绑定/动画/建筑/环境阶段（U-D8）；解除 BLOCKED 需负责人另行提供专业人体（+头部）基础网格（干净四边面/可细分、自然 A-Pose 7–7.5 头身、完整五官/手指/脚趾、关节环线、无退化/非流形、含 UV 与明确来源/许可）或正式批准其他路线并单独立项；状态 `BLOCKED / IN_REVIEW`；执行者不自评 PASS、不宣称视觉通过或正式资产 |
| DUAL-MCP-01 Phase 0 执行者交付（待独立复核） | 2026-12-23 | 执行者验证 `~/.warfire/smoke/dual-mcp-mvp-20261223/`（`EVIDENCE.md` SHA-256 `bb139030e5d55ff85943329dbe3f68cc9d3eab5f208a7a028e50154550d3f112`、`ROUTE_GATE.md` SHA-256 `8b490bf92d1f80a39204e6a72eef37485f60c4bbff772613d53d095261f6e19f`、`PREVIEW_USAGE.md` SHA-256 `bed3d574f158fcb5c1ddc671e800dbee7afb6657a16416b6bedda031697bb8c0`；`evidence/phase0_results.json`、`evidence/bridge_tests.json`、`evidence/sculpt_compare.json`、`evidence/timings_resources.json`、`evidence/cleanup.json`）；MCP `EL4CTEO/rust-blender-mcp v0.6.0`（Apache-2.0，隔离/回环 127.0.0.1:19876/guarded/验证后卸载）。**执行者门禁评估：`PHASE0_PASS`（19/19 关键检查通过），待 OpenCode / 项目负责人独立复核；执行者不得据此自写 VERIFIED 或启动 R4-B1**：可见 Blender 5.3.1 GUI + MCP 附着/断连重连；Live Preview Bridge v1→v2 自动刷新、半写/坏 SHA/过期/重复拒绝、keep=4 清理、GUI 重启恢复、轮询 1.371 次/秒；GUI Sculpt 3 笔触（Draw ADD/SUBTRACT/ADD，移动 34/34/33 顶点）→ 全新 GUI 无 MCP 重放 8066 顶点 digest 完全一致（0 差异顶点、最大坐标差 0.0），CLI headless 加载/渲染/另存一致；GUI/MCP 杀死后 CLI 独立完成 v9+render；卸载清理无残留、全局 Blender 配置未改 | GOV-004 已登记 U-D10（解除角色试点暂缓、双通道路线、Phase 0 门禁先行；Phase 0 未独立复核通过前 R4-B1/B2 保持 PLANNED 不启动）；限制：首次隔离配置 Quick Setup 对话框、guarded 下默认仅 Draw 笔刷、`look` 默认 solid 灰色、计时单次采样、GPU 未采样；详见证据 `EVIDENCE.md` / `ROUTE_GATE.md`；独立复核结论待负责人/OpenCode 填写 |
> 说明：上表历史结论依据仓库内既有记录（`docs/PROJECT_LOG.md`、提交历史、`EVIDENCE*.md` 与项目负责人本轮任务上下文）整理；未发现更细粒度的历史逐条评审记录，故按已知事实记录，不扩写未证实细节。M1B/M1B-R 的具体缺陷编号以 [DEFECT_REGISTER.md](DEFECT_REGISTER.md) 与当前台账为准。

## 2. 后续复核模板

复核时复制以下模板到本节末尾并按时间倒序/正序追加（保持只读历史，不覆盖旧记录）：

```markdown
### 复核记录：<任务/批次 ID>（<YYYY-MM-DD>）

- 复核人：<项目负责人 / 独立复核人姓名或角色>（执行者不得自填此项作为独立复核）
- 被复核提交：`<40 位 commit SHA>`；分支/基线：`HEAD == origin/main == <SHA>`
- 证据目录：`~/.warfire/smoke/<dir>/`
- 关键证据：`EVIDENCE.md` SHA-256 `<hash>`；`validator_report.json`（<passed>/<total>）；日志/截图要点
- 自检结果（供参考，不等同独立复核）：<列出已实际运行的测试与结果；未运行项明确写“未运行”>
- 复核范围：<代码/脚本/配置/文档/证据/真机现状>
- 复核结论：<VERIFIED / REWORK / DEFERRED / BLOCKED + 说明>
- 项目负责人决定：<如 U-D* 编号与结论；无则写“无”>
- 未解决项/后续任务：<缺陷 ID、BACKLOG、待补证据或负责人确认事项>
- 备注：<限制、假设、需人工/真机/参考图支持项>
```

复核检查要点：

1. 是否遵守边界（未改禁止目录、未提交二进制/权重、未放宽阈值、未伪造通过）。
2. `EVIDENCE.md` 是否如实记录实际环境/基线/旧证据状态/未执行项；参考图与外部工具是否如实披露。
3. 测试与校验是否真实运行：`validate_assets.py --require-godot-evidence`、`test_art_pipeline.py`、SHA/文档链接/`git diff --check`；不把未运行写成通过。
4. 视觉/方向/文档合规项由项目负责人查看实际截图/预览后判断；自动校验通过不得替代视觉验收。
