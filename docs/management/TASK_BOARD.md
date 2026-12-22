# 任务看板（TASK_BOARD）

> 更新时间：2026-12-22（M1B-R3-D 最终收口；M1B-R3-A/B/C/D 整体 IN_REVIEW，P0 视觉待项目负责人确认）
> 状态规则见 [README.md](README.md)。执行者只能在自身交付上标 `IN_REVIEW`；`VERIFIED`/`REWORK` 由项目负责人或独立复核填写。
> 当前产品代码基线仍为 `0369aa87827779a92a21312ec803272aa37c8438`（未在本批修改产品代码/内容包）。

## 1. 历史与当前任务

| 任务ID | 范围 | 状态 | 负责/分批提交 | 证据路径 | 复核结论/待办 |
|---|---|---|---|---|---|
| M1A | 本机 Blender / Godot / 渲染 / 资料生产环境只读检查 | VERIFIED（2026-12-21 检查 PASS） | 无独立仓库提交（本机证据） | `~/.warfire/smoke/m1-blender-env-20261221/ENVIRONMENT_REPORT.md` | 环境检查 PASS（Blender 5.3.1 arm64 / Godot 4.8.stable.official.6b1d9928d）；不代表 P0 视觉或真机验收 |
| M1B | P0 古埃及美术/坐标技术原型：相机标定、8 方向 Idle/Walk、城镇中心、环境/资源/地表样张、隔离 Godot 原型与 Validator | REWORK（已被后续视觉重做与收口取代） | `0f3d8d3`（feat(art): 完成 M1B 古埃及 P0 美术与坐标技术原型） | 旧目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留；旧二进制证据已覆盖，仅剩 3 份 EVIDENCE 文本快照（D-010） | 首轮复核发现交付/校验缺口（D-001/D-002/D-003/D-005/D-006）→ M1B-R 与 M1B-R2；技术不构成最终美术验收 |
| M1B-R | P0 视觉重做：村民体素融合连续皮肤+16 骨骼平滑权重+分层服饰/编篮/锄具、城镇中心收分围墙/角楼/门楼/退台主厅/遮阳棚/院落道具、修复门旗 Mask 阴影污染 | REWORK（视觉重做后仍未满足 P0 方向/文档要求，转 M1B-R3） | `88c3cc4`（增加部分模型参考图；同时纳入并行 480p 参考图工作流） | 同上只读目录的 `EVIDENCE_20261222_pre_final.md` 等文本快照 | 技术骨架保留；U-D1=A 视觉方向不批准；八方向映射错误（D-007）与模型未按文档/提示词构造（D-008）由 M1B-R3 修正 |
| M1B-R2 | M1B-R 的 P0 证据与校验收口：收紧 Mask 阈值、关闭 D-002/D-005、clean/annotated 截图拆分、参考图披露、负向夹具、M1B vs M1B-R 对比与地表拼接检查 | REWORK（**技术收口已通过独立复核**；**U-D1=A：仅接受为技术样张，视觉方向不批准**） | `ac5579edd8cf5350f4b2f0d324e8fabb1a3cfa71` | `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`（SHA-256 `fbda2feec10c0bb8f5189dfe7528c544b732e9884a12538eff692bc97036c9a0`） | 技术项：Validator 105/105、6 clean + 5 annotated 真实截图、Eevee median 0.5995s / Cycles Metal median 2.0054s；项目负责人决定见 [DECISIONS.md](DECISIONS.md) U-D1=A；视觉返工由 M1B-R3 承担 |
| M1B-R3-A | 修正八方向视角映射（config v2 `direction_table` 单一真源、真实正交投影校验、旧表/180°错表拒绝）+ 古埃及 Age I 村民按 P00/P01/P12/P15 重做（A-Pose、头巾/宽领/褶裥裙/凉鞋/编篮/锄具、Idle8/Walk10/Gather8/Build8 全 8 方向、P01 视图 9 项、Validator v3 158 检查与 10 个负向夹具） | IN_REVIEW | 待推送 `fix(art): M1B-R3-A 修正八方向映射并重做古埃及村民`（提交 SHA 见 `git log`） | `~/.warfire/smoke/m1b-r3-work-20261222/`（工作目录；previews/villager_orientation_reference.png、villager_views_sheet.png、villager_*_8dirs.png、validator_report.json、logs/*） | 执行者自检：`direction_validation max_angle_error_deg=0.0`（容差 0.5°）、Mask 4.97%–9.88%、帧高 129–160px、Validator 158/158、`test_art_pipeline.py` negative_fixtures=10、Godot 四动作切换 64/80/64/64 通过；待项目负责人/独立复核确认 D-007 修复与视觉方向；城镇中心/地表/植被/资源/07 指南针/最终全量证据留 M1B-R3-B/C/D/E |
| M1B-R3-B | 古埃及 Age I 城镇中心按 P00/P03/P14/P15、A/B、ART_DIRECTION 重做：泥砖行政院院落/收分围墙角楼/门楼深门洞木门台阶/退台主厅+上层室/棕榈木梁/木柱门廊/条纹遮阳棚/两条蓝布门旗/院落道具；去展示底座与太阳徽记；768×768 画布锚点 (384,560)、front_axis=local_+Y、5×5 视觉 footprint（逻辑 UNSET）、独立阴影；P03 front/back/left/right/plan/breakdown/materials/team_mask_regions 视图与预览 | IN_REVIEW | 待推送 `fix(art): M1B-R3-B 按文档重做古埃及城镇中心`（提交 SHA 见 `git log`） | `~/.warfire/smoke/m1b-r3-work-20261222/`（`EVIDENCE_M1B-R3-B.md`、`previews/town_center_views_sheet.png`、`town_center_breakdown.png`、`town_center_materials.png`、`runtime/.../town_center/`、`validator_report.json`） | 执行者自检：总高 3.6855、sprite bbox (94,207,674,704) 位于 5×5 菱形内、Mask 1.42%（2557/179973，阈值 0.002–0.05）、Validator v3 169/169、14 个负向夹具（含缺城镇视图/旧 canvas/缺 mask/错误 footprint）、Godot 6 clean+5 annotated 通过；待项目负责人/独立复核确认视觉；三态/升级/建筑动画及生产级拓扑/UV 列 BACKLOG；地表/植被/资源/07 指南针/最终全量证据留 M1B-R3-C/D/E |
| M1B-R3-C | 地表与自然/资源按 P06–P11 与 C §15–22 重做：3×512 无缝正俯视母版→4×4 宏采样 128×64 等轴测瓦片（96 格=48 变体+45 连接+2 旧过渡+1 三地形交汇）、Godot 自动连接映射；棕榈节纹/三圈羽叶/2 变体；灌木/岩石/浆果/金矿重做 + 5 资产正/侧/顶/材质 4 视图 | IN_REVIEW | 待推送 `fix(art): M1B-R3-C 按文档重做地表与自然样张`（提交 SHA 见 `git log`） | `~/.warfire/smoke/m1b-r3-work-20261222/`（`EVIDENCE_M1B-R3-C.md`、`previews/terrain_topdown_masters.png`、`terrain_tile_samples.png`、`terrain_mosaic_check.png`、`terrain_triple_junction_sample.png`、`environment_views_sheet.png`、`validator_report.json`） | 执行者自检：母版 seam≈内部像素差、96 瓦片/3 对×15 mask/5 类形状、边缘语义与三地形交汇通过、Godot `TERRAIN_AUTOTILE_CHECK base=469 grass_sand=23 sand_water=21 grass_water=16 used=529 ok=true`、Validator v3 287/287、16 个负向夹具（含缺连接瓦片/缺 props 视图）；待负责人/独立复核视觉；道路/桥梁/沼泽/全部主题/水波动画/4–8 全棕榈变体列 BACKLOG；Godot 07/三档缩放/最终全量证据留 M1B-R3-D/E |
| M1B-R3-D | Godot 4.8 原型升级（6 clean + 6 annotated 截图、07 方向指南针、近/标准/远三档缩放合成）、全新最终证据目录从零全量生成、Validator v3 289/289 与 17 负向夹具、`test_art_pipeline.py` 静态守卫、`tools/ci.sh` 快速门禁一次、文档/状态/哈希/EVIDENCE 收口 | IN_REVIEW | 待推送 `fix(art): M1B-R3-D 收口古埃及 P0 证据与 Godot 校验`（提交 SHA 见 `git log`；M1B-R3-A/B/C/D 整体 IN_REVIEW） | `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（`EVIDENCE.md`、`screenshots/` 6、`annotated/` 6、`previews/` 17、`validator_report.json`、`logs/`） | 执行者自检：`GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`；`ORIENTATION_COMPASS_CHECK`/`SCALE_ZOOM_CHECK`/`TERRAIN_AUTOTILE_CHECK`/`QUALITY_TIER_CHECK` 通过；Validator v3 289/289（699 runtime files）；17 负向夹具；`test_art_pipeline.py`、`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check`、`tools/ci.sh` 快速门禁 PASS（未跑 `--full`）；D-007/D-008 待独立复核；P0 视觉不获执行者宣称通过 |
| GOV-001 | 建立 `docs/management/` 任务板、缺陷台账、评审记录、决策记录；同步 `docs/ENVIRONMENT.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md` 与 `SHA256SUMS.txt` | IN_REVIEW | `3468fca69a29f36962a09758e5c5d26097ac4f73`（`docs(management): 建立任务板、缺陷台账与评审记录`） | `docs/management/*`、`docs/ENVIRONMENT.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`、`docs/INDEX.md` | 待项目负责人/独立复核确认；修正 D-009、D-011（均标 IN_REVIEW）；U-D2/D-004 已登记 DEFERRED；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过 |
| DEV-BASELINE | 已连接真机现状核验（OPPO PFVM10 安装/启动已有测试包；iPhone 11 设备/安装状态确认；Xiaomi 未连接如实记录）；仅验证现状，不重新打包/签名/清数据 | IN_REVIEW | `docs(qa): 记录已连接真机基线状态`（提交 SHA 见 `git log` 最新文档提交） | `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`（SHA-256 `62a9c57d241e6698fa21261bd585918c2ce1b510c31a3a4b96d406c04230881f`） | **已核验（待复核，D-012）**：OPPO 安装前为 `uiux-next` 包（base.apk `e8236308…`），`adb install -r` 既有 `uiux-third-batch1-20261218-005702/Warfire.apk` 成功、设备内 base.apk 哈希一致 `24695bc6…0fd8`、COLD 启动 2.516s 成功并显示 Boot 大厅 v0.1.0，logcat 无 FATAL；iPhone 11 `devicectl install`/`process launch` 既有 IPA 成功（PID 11245，截图显示 Boot 大厅 v0.1.0）；Xiaomi `e0ca50c3` 未连接；仅自动安装/启动事实，不是产品级 QA；待复核方确认状态 |
| BLD-CAP-01 | Blender 5.3.1 后台自动化 20 项能力矩阵（五类归类、命令/日志/退出码/证据、P0/P1 生产结论） | PLANNED（U-D4 已授权，本批不执行） | 待分配（后续 `feat(art): 完成 Blender 自动化能力与视觉闭环专项验证`） | 预留 `~/.warfire/smoke/m1-blender-capability-20261222/`、`tools/blender_capability/` | 不得凭记忆断言可行；需真实执行记录 |
| BLD-CAP-02 | Blender MCP 候选评估（≥2 候选）+ 隔离 10 项验证（固定版本、`~/.warfire/env/`、仅 127.0.0.1、可卸载、不污染全局配置） | PLANNED（U-D4 已授权，本批不执行） | 待分配 | 预留 `~/.warfire/smoke/m1-blender-capability-20261222/` | 记录来源/许可/版本/哈希/监听/卸载证据；不兼容或不可信即 BLOCKED |
| BLD-CAP-03 | AI 多模态读图视觉闭环（≥3–5 图、2 轮迭代）+ 本地开源 Image-to-3D 可行性（不上传素材、输出不作为正式资产） | PLANNED（U-D5 已授权，本批不执行） | 待分配 | 预留 `~/.warfire/smoke/m1-blender-capability-20261222/` | 输出仅本机 smoke；记录许可/体积/耗时/质量/限制；不作为 P0 正式资产 |

## 2. BACKLOG（未进入当前批准范围）

> 以下条目不在 GOV-001 / DEV-BASELINE / M1B-R3-A/B/C/D 当前范围承诺内；保留为后续独立批准任务，不得在报告中伪装为已完成。状态默认 `PLANNED` 或 `DEFERRED`。

| 编号 | 内容 | 状态 | 说明 |
|---|---|---|---|
| BL-001 | 建筑三态（normal/damaged/constructing）、时代升级外观、建筑动画 | PLANNED | 城镇中心 P0 本轮仅静态单态 normal |
| BL-002 | Attack / Hurt / Death 等正式动作全集与生产级动画清洗 | PLANNED | M1B-R3-A 村民 P0 已含 Idle/Walk/Gather/Build 各 8 方向；Attack/Hurt/Death 等仍 UNSET/BACKLOG |
| BL-003 | 20 文明 / 四时代完整资产 | PLANNED | 当前仅古埃及 Age I P0 样张，未批量生产 |
| BL-004 | 棕榈 4–8 全变体与全部地表候选组合、完整道路/桥梁/沼泽/水岸体系 | PLANNED | P06/P09/P10 后续扩展；不引入高低地/悬崖/坡道/通行倍率修改 |
| BL-005 | 正式内容包 / Schema / 地图 / 产品工程接入 | PLANNED | 需对应 ADR/规范/任务另行批准；不得把 P0 样张直接写入内容包或产品 |
| BL-006 | `art_assets/**` 参考图存储 / README / 元数据 / Git LFS 配置（D-004） | DEFERRED | 项目负责人 U-D2 暂缓；本批不动 `art_assets/**`、不配 LFS |
| BL-007 | 真机产品级 QA / 性能验收 / 多设备矩阵 | PLANNED | DEV-BASELINE 仅已有包现状核验，不替代真机产品级验收 |
| BL-008 | VFX 完整集、水波动画、正式低画质简化与最终帧率/FPS 冻结 | PLANNED | 当前为 P0 临时节奏与 PROVISIONAL 样张 |
| BL-009 | 正式发布签名/商店配置/正式发布包 | PLANNED | 仍未开始；沿用现有开发调试标识 |
