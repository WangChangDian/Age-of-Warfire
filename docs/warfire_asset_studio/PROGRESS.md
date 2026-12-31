# Warfire Asset Studio V1.0 · 开发进度

> 2026-12-31 · WAS-051 窗口可达性专项修复已完成源码调整。浏览器结果见 QA_RESULTS.md，保留其他交付项的原验收状态。

> **2026-12-29 · 收尾复核**　本轮工作区已有动作多选、模板扩展、前置拦截与说明弹层修改。交付结论与未完成项见独立审计及 STATUS，以下保留原阶段记录。 [审计报告与清单](FINAL_AUDIT.md)

> 唯一进度入口。每个阶段记录实际完成、测试证据、启动方式、已知问题与下一阶段任务；不把计划写成已完成。

- 当前阶段：**第十一轮收尾批次 2（统一前置条件 + 批量恢复）整改中/待监督独立复验**；批次 0/0.1/1 全部未提交改动保留，新增 6 项回归后完整 **249/249 OK（684.759s，0 skipped）**，前端 vue-tsc 通过、Vite 108 modules / 1.14s；真实 Mac 探针 `ROUND11_BATCH2_REAL_PROBE_OK`、Chrome `ROUND11_BATCH2_PRECONDITION_UI_OK` 与 `UI_SMOKE_OK`；R10-18-R1/R10-19 已由监督方独立复验通过/关闭；未 commit/push。未调用收费 API/上传/TRELLIS.2；未实机 Blender 4.3.2；正式复杂美术与 Tauri 桌面人工验收未测。
- 最近更新：2026-12-31
- 现行架构：[ADR-0028](../adr/0028-lightweight-warfire-asset-studio.md)
- 复用审计：[P0_REUSE_AUDIT.md](P0_REUSE_AUDIT.md)
- 应用说明：[apps/warfire_asset_studio/README.md](../../apps/warfire_asset_studio/README.md)




## 第十一轮收尾批次 2 状态（2026-12-31，整改中 / 待监督独立复验）

- **唯一权威前置判定**：`batch.py` 的 `operation_precondition()`、`precondition_bundle()`、`retry_precondition()` 与 `precheck_row()` 统一覆盖源版本/类别/终态 multi-armature/同骨架多 skin pending、无骨架/未绑定、candidate/estimated、rest 缺失/签名/哈希、manifest/引用、动作/模板/joint/装备、换版等；API 无效请求在 job/Blender 前返回 409（`X-WAS-Precondition-Code`），无版本/指针/缓存变化。工具依赖按 `inspect`（无工具）、`static_export`（仅 Godot）、动态作业（Blender 5.3.1 + Godot 4.8）拆分。
- **批量恢复**：失败行保持显式重试、checkpoint 按 rig/equip/action 指纹局部失效、`recover_interrupted_jobs` 原子同步 row/counts/state、`source_version_superseded` 换版失效、损坏缓存不复用；单件/批量/恢复 UI 使用同一服务端 `preconditions` / `recovery` / `retry_precondition`，无效主按钮禁用并显示直接原因与唯一恢复入口。
- **真实执行**：`tests/round11_batch2_recovery_probe.py`（Blender 5.3.1 + Godot 4.8，临时 workspace）通过六行 5/1、罗马排除后 ready 3→2、换模板仍排除、华夏换剑单行保留 `elbow_test`+`idle`、玛雅补盾失败续跑、阶段边界取消/重启中断、损坏缓存 v0003 与旧快照 409；`round11_batch2_precondition_ui.py` 与 `ui_smoke.py` 通过。
- **回归与状态**：`run_tests.sh` → **Ran 249 tests in 684.759s — OK（0 skipped）**，Vue **108 modules / 1.14s**；批次 0/0.1/1 的 243 项基线全部保留，新增 6 项回归。R10-18-R1、R10-19 已由监督方独立复验通过/关闭；本批统一前置与批量恢复仍为**整改中/待监督独立复验**，等待监督方重新冻结快照独立复验，不自行关闭。
- **边界**：未实机 Blender 4.3.2、未调用收费 API、未安装外部权重/TRELLIS.2、未做长时压测/正式复杂美术人工验收；ad-hoc 仅本机内部使用，对外分发合规暂缓。

> 历史口径说明：以下“第十一轮收尾批次 1”记录为当轮开发自测状态；R10-18-R1、R10-19 后续已由监督方独立复验通过/关闭，历史行保留不删改。

## 第十一轮收尾批次 1 状态（2026-12-30，整改中 / 待监督独立复验）

- **基线**：`Age-of-Warfire-was-batch0`（`was-final-audit-batch0`，HEAD `8597122`）保留批次 0/0.1 的 43 文件与默认 TMPDIR 夹具修复，不另起基线；未 commit/push、未改 `.supervision/`、未改用户原始 GLB、未调用收费 API/上传/TRELLIS.2。
- **R10-18-R1**：`glb_inspect.py` 的 `terminal_multi_skin_assembly` 改为按已引用 skin 的 joint node 集合判定：同 armature 全量/子集多 skin（metadata-free）不再误判终态，进入 infer/recovery → `estimated=true/pending` 候选、latest 不变，人工确认后可派生；真实多 armature 组合及 R10-03 同名不同 node/重复 joint/额外 joint 继续 fail-closed 拒绝。
- **R10-19**：`subprocess_env.py` 统一 `blender_script_command()`，在 `pipeline.py` 三个 Blender 调用入口和 `mounts.py` `_run_blender` 的 `--python` 前注入 `--python-expr "import sys; sys.dont_write_bytecode=True"`；10 个 Blender adapter 顶部设置 `sys.dont_write_bytecode=True`。`package_verify.py --smoke` 复制完整 `.app` 到临时目录，使用 bundle 内 `mannequin_static.glb` 运行真实 bundled backend rig（Blender 5.3.1 + Godot 4.8），核验任务成功、bundle 文件集合/哈希不变、0 pyc、strict codesign、`verify_tree`；`build_app.sh` 预发布与 dist 阶段均运行。
- **实跑**：红测 R10-18 `2 tests FAILED (failures=3)`、R10-19 `6 tests FAILED (failures=11, errors=3)`；修复后分别为 `14.484s OK`、`1.084s OK`。完整 `run_tests.sh` → **Ran 243 tests in 700.115s — OK（0 skipped）**，`vue-tsc` + Vite **108 modules / 1.12s**；真实 Chrome `UI_SMOKE_OK`（18 屏/0 error）；Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）。
- **Release/安装**：`dist/Warfire Asset Studio.app` 92M（`WAS_BUNDLE_VERIFY_OK files=2406 macho=98 symlinks=0 sbom_packages=514 bytes=90773011`、`WAS_RELOCATED_BLENDER_BIND_OK ... digest=d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177 pycache=0`、`WAS_RELOCATED_SMOKE_OK`）；`~/Applications/Warfire Asset Studio.app` 安装副本实际嵌入 rig 任务前后均为 2406 files / digest `adefe8cf5fcbed8d1d8efe6eedb0c9fb01485c3eff106cac2ec0c31d55c50b42`、0 pyc、strict codesign 和 `package_verify --smoke` 通过；源码→Release→安装 **35/35**。
- **状态/边界**：**R10-18-R1、R10-19 整改中/待监督独立复验**，不得自行关闭；R10-02/R10-03/R10-11/R10-13/R10-17 已关闭项保持关闭。`.app` 自动 smoke 实际覆盖 bind；`bone_edit`/`extract_rest_record`/render 的 bundle 内迁移任务未单独跑（其命令构造和 adapter 防护由自动单测覆盖）；未实机 Blender 4.3.2、未做收费 API/长时压测/正式复杂美术人工验收、未做 Developer ID/公证。

## 第十轮最终复验（Final Audit）后续整改状态（2026-12-29，整改中 / 待监督独立复验）

- 监督结论：2026-12-29 第十轮最终复验（Final Audit）后续整改：监督方已确认 **R9-03/R9-04/R9-05 与 R10-01/R10-04/R10-05/R10-06/R10-07/R10-08/R10-09/R10-10/R10-12/R10-14/R10-15/R10-16 已通过/关闭**；**R10-02、R10-03、R10-11、R10-13、R10-17、R10-18 整改中/待监督独立复验**。
- 本轮修复：R10-03 joint node 身份校验/候选恢复共用；R10-11 完整 0/1 类别签名与新增类别 guard（保留 local 局部写入、锁定区零修改、失败原子性）；R10-02/R10-13 coordinate-only 恢复为未核验 estimated 候选（`bind_report_unverified`）而不是洗成 exact，顶层矛盾字段继续拒绝，`REST_RULE_VERSION` 升至 `v5` 使旧 v4 缓存不命中；R10-17 README 同步；R10-18 多骨架组合终态：`inspect_glb.terminal_multi_skin_assembly`、`rig/bone_edit/equip/actions/action/weight_edit/mesh_repair` 前置拒绝、`compose`/组合 API 字段、`MountsView` 提示与文档。
- 红→绿：8 个定向负例修复前 **8 FAIL**；修复后 7 个后端专项 **Ran 7 tests in 27.286s OK**、R10 合同+便携 **40/40 OK（95.846s）**。
- 最终实测：完整 `run_tests.sh` → **231/231 OK（708.045s，0 skipped）**；前端 Vite **103 modules / 3.49s**；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）；真实 Chrome 全组与 `UI_SMOKE_OK`（18 屏/0 error，含组合终态边界提示）；Release `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`、strict codesign/双 smoke/35/35 源码同步；安装版 App PID 87558 / backend PID 87579 / `127.0.0.1:53707`，`/api/health` ok=true；未 commit/push、未改 `.supervision/`，用户两份 GLB SHA 未变。
- **状态/边界**：R10-02/R10-03/R10-11/R10-13/R10-17/R10-18 仍仅“整改中/待监督独立复验”；方案 A 拒绝多组 `JOINTS_n/WEIGHTS_n`；未实机 Blender 4.3.2、未调用收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批；ad-hoc 仅本机内部；历史坏版本不自动清理。

## 第十轮独立复验（Re-audit）后续整改状态（历史，上一轮；以顶部最终复验为准）



- 监督独立复验已关闭 R10-01/04/05/06/10/12/14/15 与 R9-03/04/05，R10-02 主路径通过；仍开放 R10-03/16/07/08/09/11/13。本轮已逐项整改：全局 skin 覆盖、mesh_repair has_skin 门禁、编辑会话全清与 dirty 确认阻断、armature-local 旋转镜像/root-scale legacy 拓扑、真局部 `local_vertex_envelope` + 逐顶点跨肢签名 guard（20k 性能/失败注入）、connection/provenance/actual-map/transform_axes/恢复矛盾 fail-closed；`compose_mount.py` 移除组合多骨架 partial rest extras。
- 实测：完整 `scripts/run_tests.sh` **Ran 231 tests in 661.590s — OK（0 skipped）**；前端 103 modules / 1.08s；`ROUND10_REST_ROUNDTRIP_OK`（Blender 5.3.1/Godot 4.8，0.0m 端点/共享间隙，elbow_test+idle 全覆盖）；`test_p5_mounts` 11/11、`test_round5_mounts` 8/8、P2/P3/P6/R8 链绿；真实 Chrome `ROUND10_SKELETON_EDITING_UI_OK`、`ROUND10_POSE_PREVIEW_UI_OK`（root scale .5/2、z90/-z90/nested 镜像）、`ROUND10_THICK_SNAP_UI_OK`（ambiguous=true）、`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`；用户 GLB SHA 未变。
- Release：92M（Tauri 85.46MiB；`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`，`WAS_RELOCATED_SMOKE_OK`）；dist/安装副本 strict codesign、双 smoke、源码同步 35/35；新安装版 App PID 45483/backend PID 45507/`127.0.0.1:60660` `/api/health` ok=true。
- **R10-03/07/08/09/11/13/16 仍为整改中/待监督独立复验**；未实机 Blender 4.3.2、方案 A 拒绝多组 JOINTS/WEIGHTS、未做收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批、ad-hoc 仅内部、历史坏版本不自动清理；未 commit/push，未改 `.supervision/`。

## 第十轮独立复验整改最终状态（R10-01～R10-15，2026-12-29，整改中 / 待监督独立复验）

- **修复范围**：按 `.supervision/ROUND10_REPORT.md`、`ROUND10_ISSUES.md`、`HANDOFF_ROUND10.md` 完成 S0/S1/S2/S3 整改；状态统一仅写“整改中/待监督独立复验”。未修改 `.supervision/`、未 commit/push、未调用收费 API/上传/TRELLIS.2；用户原件只读。
- **实现**：派生链 estimated 候选前置拒绝与确认继承；rest v3 签名字段/来源校验/恢复防洗白；多组 JOINTS/WEIGHTS 显式拒绝、v2 record 精确覆盖全部 skin joints、IBM count/type/shape/row4/一致映射严格校验；父节点/多 skin bone_edit 与 mount compose 变换/IBM 保持；`twoBoneIk.ts` 不等长/NaN/退化修正；Rigging 状态复位/固定镜像轴/local 拓扑/0.1mm 容差/真正 local 权重/跨肢串权阻断/模板缓存键/X-ray 遮挡/姿态互斥；默认用户 GLB 路径硬断言、`run_tests.sh` 对 skip 失败、真实 overlap 深度锁定；`apply_actions.py` 的 `WAS_Bake_*` helper root 追加到 rest record 并由 pipeline 限制 delta，保证挂点动作链。
- **最终实测**：完整 `apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 228 tests in 600.813s — OK（0 skipped）**，前端 `vue-tsc --noEmit` + Vite build **103 modules / 1.05s**；`test_round10_rest_contract` 19/19、`test_round10_topology_contract` 8/8、`test_round10_supervision_contract` 6/6；`ROUND10_REST_ROUNDTRIP_OK`（Blender 5.3.1/Godot 4.8，0.0m 未动端点/共享间隙，elbow_test+idle 全片段）；`test_p5_mounts` 11/11、P2/P3/P6/Round2/R8 真实链全绿；真实 Chrome `ROUND10_SKELETON_EDITING_UI_OK`、`ROUND10_POSE_PREVIEW_UI_OK`（legacy 0.01/0.1/1/10 尺度）、`ROUND10_THICK_SNAP_UI_OK`（`overlap_ambiguous=true`、depth 4.506845→4.506845、用户 textured SHA 31ba6714…efe8 不变）、`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`。
- **Release/安装**：`dist/Warfire Asset Studio.app` 92M（Tauri 85.45MiB；`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 sbom_packages=514 bytes=90625921`，`WAS_RELOCATED_SMOKE_OK`）；安装副本 `~/Applications/Warfire Asset Studio.app` 同包，严格 codesign 两处通过、两份 `package_verify --smoke` 通过；源码→Release→安装后端 **35/35**，self-test 4/4；新安装版已启动（App PID 69458/backend PID 69482/`127.0.0.1:62478`，`/api/health` ok=true）。
- **未验证边界**：未实机 Blender 4.3.2；方案 A 显式拒绝多组 JOINTS/WEIGHTS；未做收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批；内部 ad-hoc 包仅本机使用，非 Developer ID/公证；历史坏版本不自动清理。**等待监督方独立复验后关闭 R10-01～R10-15 与 R9-03/R9-04/R9-05。**

> 以下为第十轮中间实现记录（214 项中间结果），已被上方 228 项最终整改结果取代。

## 第十轮监督整改：提示词 1、2（2026-12-29，整改中 / 待复验）

- 本轮只实施提示词 1（唯一骨架真值/缓存/元数据恢复）与提示词 2（共享拓扑联动、实体显示/拾取、吸附、权重保护、FK/IK 姿态预览）；未实施提示词 3/4、52 根精细人形模板、新拟合阈值或 Blender 4.3.2 兼容。
- 代码结果：新增 `backend/.../rest_contract.py`、`blender_scripts/extract_rest_record.py`、`frontend/src/boneTopology.ts`、`frontend/src/twoBoneIk.ts` 与 R10 专项测试；`bind_template.py` 初绑写 `was_bone_rest` extras + `export_extras=True`；`glb_inspect.py` 验证真实节点/IBM/多 skin/缩放父节点并拒绝损坏元数据；`pipeline.py` 升 `was-p2-blender53-godot48-r8`/`was-rest-skeleton-v2` 缓存，派生链继承并比对，缺失元数据优先从 manifest/report/`editable.blend` 恢复，不能恢复则生成 `estimated=true` 待确认候选（人工确认前不改 latest/published）；`bone_edit.py` 默认 preserve，显式 local/full + 锁区；`threeBoneOverlay.ts`/`GlbViewer.vue`/`RiggingView.vue` 实现实体骨段/球/拾取/共享拓扑/局部隔离/正侧背/聚焦/中点吸附与深度锁/镜像/撤销重做取消/FK 与手脚双骨 IK（不写回 rest）。
- 验证（真实结果）：`apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 214 tests in 532.028s — OK**（旧 195 项全部保留 + 本轮 19 项；无 skip/fail；`/tmp/was_r10_full.log`），frontend typecheck + build 103 modules；`test_round10_rest_contract` 11/11、`test_round10_topology_contract` 8/8；真实 Chrome `ROUND10_SKELETON_EDITING_UI_OK`（共享分叉/offset/子树/镜像 9 px/两次撤销/Esc 取消/8 px hit/28 px miss/正侧背/聚焦/11 px 关节/20 px 拾取）、`ROUND10_POSE_PREVIEW_UI_OK`（共享向量 4 项、IK 77.643°/3e-8 m、过远 5°/过近 150°、pointer drag、隔离 2 骨）、`ROUND10_THICK_SNAP_UI_OK`（用户 textured 隔离副本 0.208941 m 厚、3 候选、原件 SHA 不变）、`ROUND10_LEGACY_CONFIRM_UI_OK`（candidate v0002/estimated，latest 仍 v0001；确认后 v0002）；`ROUND10_REST_ROUNDTRIP_OK`（bent_elbow 两轮编辑 + idle，未动端点/共享间隙 0.0 m，Godot 4.8 两段全覆盖；CSV `docs/warfire_asset_studio/evidence/round10/rest_endpoint_roundtrip.csv`）；`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK` 均复跑通过。
- 内部包重建：`build_app.sh release` → `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90590471`、`WAS_RELOCATED_SMOKE_OK`，默认 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app` 92M；可选安装 `~/Applications/Warfire Asset Studio.app` 同包；严格 `codesign` 两份通过，安装副本 `package_verify --smoke` 通过；源码/dist/安装副本后端 **35/35** 匹配、同步自测 4/4；ad-hoc 包仅内部使用，未 commit/push。
- 未验证：提示词 3/4、52 根精细模板、手指/指缝（standard_humanoid_18 无手指）、新拟合精度阈值、Blender 4.3.2、正式复杂资产人工美术验收、收费 API/上传/TRELLIS.2；原件未改、未修改 `.supervision/`、未 commit/push。**本轮全部项与 R9-03/R9-04/R9-05 状态：整改中 / 待监督独立复验。**

## 阶段总览

| 阶段 | 状态 | 完成标准摘要 |
|---|---|---|
| P0 复用检查 | **已完成并通过独立复核** | 环境/既有模块/交接基线/离线测试记录在 `P0_REUSE_AUDIT.md` |
| P1 离线单件 | **核心验证通过** | 静态人偶纵切、真实 Blender 绑定/动作、Godot 导入与版本恢复测试通过 |
| P2 批量核心 | **核心验证通过** | 批量快照/预检/执行、装备组合/清空、缓存父版本隔离、原子更新与取消恢复通过 |
| P3 双产物 | **独立复验通过并保持关闭（R5-04/R5-08/R4-01/R4-03）** | 八方向双通道图集/遮罩、时间轴/音效、Godot 真实播放/事件/音频与缓存/并发/交换门禁经第六/七轮独立复验通过 |
| P4 线上静态建模 | **第四轮条件通过；真实付费未测** | 仅静态图生 GLB；Ark/fal 传输契约、闸门、幂等与恢复测试通过；开发/自动测试未发真实请求 |
| P5 骑乘与复杂资产 | **独立复验通过并保持关闭（R4-04）；正式复杂 GLB 未验收** | 四足/战象/战车夹具、骑手真实动作、pose/轮轴/版本锁定与基础发布经独立复验通过；正式复杂 GLB 仍未验收 |
| P6 交付 | **独立复验通过并保持关闭（R4-02/R4-05；R4-06 按内部范围暂缓）** | 最终 R9 工作树内部自测 Release **85.27 MiB / 磁盘 92M**，固定默认 `dist/Warfire Asset Studio.app`：`files=2403 macho=98 sbom_packages=514 bytes=90438150`；严格签名/`package_verify --smoke`/临时 Downloads 实际启动健康检查通过，源码→dist→可选安装后端 **33/33** 同步；R9-05 待监督复验，ad-hoc 包仅本机内部使用 |

## 第九轮整改 R9-01～R9-05（2026-12-27，整改中 / 待复验）

- **R9-01 自动解剖拟合与门禁**：新增 `rig_fit.py`；`bind_template.py` 按真实网格横截面分别拟合肩/肘/腕/指尖和髋/膝/踝/脚尖，独立骨段方向/长度，腕由正交截面半径最小、肘由中心线两段回归/曲率、手脚末端由真实网格截断；`anatomical_fit` 报告/门禁覆盖终端越界、关节中心线偏差、骨段网格内比例、左右对称与置信度，低置信度 `needs_manual_rig_review` 不发布。`pipeline.py` 将 `rig-anatomical-fit-v1` 纳入 rig 缓存键/manifest，自动权重增加多尺度代理重试但不降低 18 骨/0 未绑定/Top4/R8 逐片段门禁。`test_round9_anatomical_fit` 7/7；`textured_mesh`、`white_mesh`、`mannequin_static` 和 3 个不同比例/姿态参数人形真实 Blender 绑定变形通过，低置信度单椭球 API failed 无 v0002/pointer，真实 API textured rig v0002 + manifest + 新缓存命中。
- **R9-03/R9-04 设置页**：`SettingsView.vue` 统一 `reason_code` 映射（home_missing→未安装/未配置；manifest_missing/invalid、入口异常、仅真实 weights_missing→缺少模型权重文件、license_missing、policy_blocked），两页共用并显示真实 reason 与 checkpoint 权重说明；修复 flex-shrink 裁切、恢复滚动条/“共 3 项”/footer 不遮末行与窄屏单列。真实 Chrome `ROUND9_SETTINGS_UI_OK`：3 个可选工具全可见、9 种 reason 映射、1440×849/1024×768/820/480/浅色、键盘/滚轮滚动和配置按钮可用，0 浏览器 error。
- **R9-05 便携 .app**：`build_app.sh release` 将完整验证通过 `.app` 原子发布到固定默认 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`，无 zip/dmg/解压/安装器/终端；`install_app.sh` 仅可选安装/升级/回滚。README/PACKAGING 已说明默认直接双击、数据目录 `~/Library/Application Support/Warfire Asset Studio/workspace`、App 本体只读、ad-hoc/quarantine 与对外 Developer ID/公证边界；`test_round9_portable_app_delivery` 4/4。最终重建 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、Tauri 85.27 MiB/磁盘 92M、严格签名与 `package_verify --smoke` 通过，源码/ dist/可选安装后端 33/33；临时 Downloads `.app` `open -na` 后内置后端健康 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`，清理无残留。

## 第九轮 R9-02：手动骨骼编辑与实体骨骼显示（2026-12-27，整改中 / 待复验）

- **交付实现**：新增 `frontend/src/threeBoneOverlay.ts`，`GlbViewer` 不再使用细线 `SkeletonHelper`，改为八面体骨段 + 球形关节、左右/躯干分色、X-ray/半透明、悬停/选中高亮与名称标签；末端骨及选中/悬停骨提供骨末端手柄；`AnimationView` 增加显式骨骼叠加开关。标签名称复用 `boneLabel()` 中文映射，字体 27→36px，Canvas 动态宽度并按最高 2× DPR 绘制；Sprite 启用 `sizeAttenuation: true` 且世界高度随模型半径自适应，因此滚轮拉近/拉远视图时标签同步变大/变小。选中骨标签使用 `ArrowHelper` 放到模型外围并用箭头连接，位置按相机与模型半径实时重算且限制在画布内；`RiggingView` 工具栏与权重/编辑说明改为 `.rig-bottom-stack` 纵向排列。`RiggingView` 骨骼编辑默认不再要求选 X/Y/Z：关节与骨段两端直接在相机屏幕平面自由拖动，空白处左键拖动旋转视角、滚轮缩放，转到侧面可继续调前后深度；新增默认开启的“贴合模型”，拖到模型上时按鼠标射线模型前后表面中点自动吸附进肢体内部，关闭后恢复自由深度拖动；拖动期间右侧坐标/长度实时刷新，松手只记一次撤销。新增 `BoneNumberField.vue` 自定义 ▲/▼ 单步按钮替代原生 number spinner，滚轮只滚动面板不修改数值。按用户视觉反馈将骨段/关节半径因子收细约 20%（`0.028→0.022`、`0.039→0.031`）。
- **后端与版本边界**：新增 `bone_edit` job、`POST /api/assets/{asset_id}/versions/{version}/confirm`、`blender_scripts/bone_edit.py`。编辑后的 rest 位置/全长写入新候选 manifest 与 GLB `was_bone_rest` 元数据，附可编辑 `.blend`；真实重算/迁移蒙皮并保持 0 未绑定/Top4/归一化，复跑全片段 Godot 4.8 形变/时长门禁；始终生成 `candidate`，不自动切换 `published/latest`。`display_only`/`visual_only` 写回请求被拒绝。
- **验证与边界**：`backend.tests.test_round9_bone_edit` 4/4 OK（36.915s，含真实 Blender 5.3.1、Godot 4.8 和用户 `textured_mesh.glb` 临时副本；原件只读）；前端 typecheck/Vite build（101 modules）通过；真实 Chrome `ROUND9_BONE_EDITOR_UI_OK` 验证标签“右前臂”64.57×30.71px 随滚轮放大至 84.33×40.11px 并可拉回、外置 callout 横向 255.23px/箭头 86.32px 且缩放后不越界、底部说明在 1440/480 均位于按钮下方且 `overlap=false`、拖关节期间面板实时更新并可单次撤销、空白处拖 60px 相机投影移动 13.21px、自定义 ▲/▼ 单次只增减 0.01 且等待 0.9 秒不跑值、1440×900/480×800/浅色、候选保存/刷新回看/人工确认与动画叠加；Release 已重建并更新 dist 与可选 `~/Applications`。状态 **整改中 / 待复验**；已按用户指令本地提交（未 push）、未修改 `.supervision/`。

## 第八轮监督整改（历史记录；R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验关闭）

- **范围与状态**：处理 `.supervision/ROUND8_REPORT.md` / `ROUND8_ISSUES.md` 确认的 R8-01（多动作 GLB 仅验首段/指定片段仍发布）、R8-02（按名称豁免形变）、R8-05（Mac Blender 5.3.1 批量追加动作破坏保留动作且只验新增）、R8-06（环境检测放行未验证 Blender）；R8-03/R8-04 仅保留第三方 Linux 4.3.2 审计记录，不开发 4.3.2 兼容。所有 R8 问题保持**整改中/待监督独立复验**，不得自行写“完成/关闭”。
- **R8-01/R8-02 实现**：`godot_verify.py` 以 Godot 实际加载的全部片段为唯一覆盖集合，与 glTF inspection 声明清单核对（缺失/额外/重名/改名歧义阻断），`expected_action` 只作专项断言，不再缩小检查；删除 `deformation_exempt` 名称豁免，全部片段真实 17 帧采样并按 `skinned_deformation`/`pure_root_motion`/`rigid_articulated_motion`/`zero_motion` 分类，`rule_version=godot-animation-coverage-v2`。`pipeline.py` 在 rig/equip/actions/weight_edit/mesh_repair 全路径传完整最终动作清单与时长基线，`_godot_step` 与 `_manifest_matches_version` 强制全覆盖证据；`TOOLCHAIN_SIGNATURE` r6→r7，旧 r6 缓存不命中。
- **R8-05 实现**：`apply_actions.py` 保留导入动作 QUATERNION 模式，显式重采样旧动作至统一导出 fps（12fps、保持秒时长），新动作写 QUATERNION F-curve，导出前逐动作校验时长/实际运动/无非四元数曲线；`apply_equipment.py` 保留/恢复导入旋转模式。真实 Mac Blender 5.3.1/Godot 4.8：原始 `mannequin_rig` + idle 后 `elbow_test` 1.0s/真实形变 0.286036m（原 v0002 0.252751m）、idle 1.0s/0.035610m，两段均在 checks；两个好片段 + idle 均 1.0s/通过；坏保留片段 batch 失败且无新版本/pointer/cache；旧 r6 坏 v0003 不命中并生成正确 v0004。
- **R8-06 实现**：`environment.py` 新增显式 `BLENDER_VERIFIED_MATRIX=((5,3,1,"Darwin","arm64"),)`、`blender_version_supported()`、`require_verified_blender_runtime()`；真实 5.3.1 仍 ready/offline_ready，4.2.10/4.3.2/4.4/5.2/5.3.0/5.3.2/5.4 shim 全部 blocked/unverified 且不运行能力探针；依赖 Blender 的任务在步骤/Blender/缓存前 fail-fast；`docs/ENVIRONMENT.md` 登记支持矩阵与未来升级流程。未增加 4.3.2 兼容分支。
- **验证与历史清单**：修复前 R8-01/02 `Ran 10 tests in 91.688s FAILED (failures=21)`、R8-05 `FAILED (failures=3)`、R8-06 `FAILED (failures=2, errors=1)`；修复后 R8 全部新测试 `Ran 21 tests in 173.117s OK`；**完整后端 `Ran 180 tests in 490.653s — OK`**（旧 159 全部保留 + R8 21 项，无 FAIL/ERROR/skipped；`/tmp/was_r8_backend_full.log`）；监督探针复制 `/tmp` 复跑 `r8_independent_probe.py`、`check8.py`、`r8_mannequin_*_probe.py`、`r8_environment_policy_probe.py` 均符合预期；用户 `textured_mesh.glb`/`white_mesh.glb` 真实 rig 仍 passed v0002、输出 SHA 与第七轮一致且原件不变。真实旧 workspace 只读 inventory 1 资产/3 版本/2 派生版本均需复检（见 `docs/warfire_asset_studio/ROUND8_HISTORY_RECHECK.md`），未删除/覆盖/自动修复历史版本。
- **R8 内部包历史记录**：当轮 R8 整改工作树重建 Release/安装包 → `WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.16 MiB/92M、严格签名、源码/Release/安装包后端 **31/31** 一致，历史 App PID 58960/后端 58966 健康 `ok=true`。R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；当前 R9 最终包见本轮进展与 `.development/TEST_RESULTS.md`。
- **保留边界**：未实跑真实 Blender 4.3.2；未调用收费 API/长时大批量压测；显式重采样至 12fps 后形变统计与原 24fps 采样有约 0.253→0.286m 差异（未降低阈值且通过）；未改前端。等待监督方独立复验。

## 第六轮监督整改：R6-01（R5-01 残余，S1，已独立复验通过 / 关闭）

- **范围与关闭状态**：监督方第七轮（`.supervision/ROUND7_REPORT.md`、`HANDOFF_ROUND7.md`）确认 **R6-01 独立复验通过并关闭，R5-01 一并关闭，本轮无新增未关闭问题**。原两个畸形变体与全零额外组/仅第 2 组/脱离 skin 等边界变体均 `inspect.ok=false`、导入 HTTP 400、assets/versions/jobs/pointer 均 0；冻结快照后端 **159/159 OK（296.240s）**、R6 回归 8/8、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB 绑定/发布/形变、真实浏览器 UI 13/13、前端 typecheck/build、严格签名、源码同步 30/30 均通过。未修改 `.supervision/`、未调用收费 API/上传资产/安装 TRELLIS.2，原始 GLB 只读。
- **实现**：采用方案 A 显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）。`glb_inspect.py` 扫描全部影响集，对额外组报 `multiple_skin_influence_sets_unsupported` 并定位 `mesh[i] primitive[j]`/属性名/顶点；同时诊断成对/VEC4/类型与 normalized/数量/有限性/0..1/跨组归一化/非零权重重复关节/绑定 skin 局部索引，`has_skin=false`、`rig_ok=false`、`skinned_primitive_count=0`，新增 `influence_set_count/unsupported_influence_set_count/duplicate_joint_references`，`rig.rule_version=skin-binding-v3`。`pipeline.py` 将 `TOOLCHAIN_SIGNATURE` 提升为 `was-p2-blender53-godot48-r6` 定向失效旧 r5 派生缓存；源检查/产物检查/复用缓存共用 `inspect_glb`。
- **验证**：新增 `test_round6_skin_sets.py` 8 项回归，修复前初始 5 项 `FAILED (failures=12)`，修复后 `Ran 8 tests in 1.483s OK`；完整后端 **159/159 OK（300.746s）**（原 151 项全部保留，含真实 Blender 5.3.1 + Godot 4.8 绑定/形变/P5 与用户 `textured_mesh.glb`/`white_mesh.glb` 正例）；复制监督第六轮探针到 `/tmp` 复跑两变体均 `inspect.ok=false`、`has_skin=false`、导入 HTTP 400、`unexpected_acceptance=false`，`invalid_joint_index_in_set_1` 报 `JOINTS_1[0]=255` 且 `invalid_joint_references=4089`；真实 Chrome 导出 UI 回归 13/13 PASS。阈值未降低，原夹具/用户 GLB SHA 不变。
- **本地提交与提交后重建**：整改提交 `29f25cb57b415f098af7a38701678ff675f88b58`（49 文件：40 修改 + 9 新增；未使用 `git add -A`，未含 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物、`WarfireAssetStudio/` 交接包文档改动；未 push）。提交后 `build_app.sh release` → 前端 `vue-tsc --noEmit && vite build` built in 1.01s、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid；安装到 `~/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；Release 与安装副本严格签名有效，安装副本 `package_verify --smoke` → `WAS_BUNDLE_VERIFY_OK` + `WAS_RELOCATED_SMOKE_OK`；源码/Release/安装包后端 **30/30** 一致。
- **新包启动**：启动前 `package_cleanup.py --all --verify-none` → found=0/residual=0，无旧 WAS 后端/预览端口占用；安装版 App 进程（PID 69033）与内置后端（PID 69047，`127.0.0.1:59885`）运行，`GET /api/health` → `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`；旧仓库 Release 进程无残留。
- **保留边界（未写成已验证）**：方案 A 显式拒绝任意 n≥1 的 `JOINTS_n/WEIGHTS_n`（包括数值合法的多组）；未追溯清理旧工作区历史坏版本；真实 Blender 4.3.2 未实机、未调用收费 API/长时大批量压测、正式复杂 GLB/人工美术审核未做；`white_mesh.glb` 3 边界边/3 退化面输入警告仍在；Tauri 原生桌面人工逐项验收未执行；对外分发合规暂缓，ad-hoc 包仅本机内部使用。

## 第四轮监督独立复验（2026-12-26 16:59 冻结，监督方报告）

- `.supervision/ROUND4_REPORT.md` 结论：**本机内部 V1.0 主流程验收通过，未发现剩余 S0/S1**；`ROUND4_ISSUES.md` 中 R4-01～R4-06 为非阻断 S2/S3 加固项，不等同于零缺陷。
- R3-01/02/03 已由监督方独立关闭：源码/Release/安装包后端 30/30 哈希一致（`generation.py=402dd04d…d3888e5`）；staging 失败保留旧 App，开发者 7/7 故障注入与监督独立注入通过；渲染缓存篡改 atlas/quality/Godot 后不再命中并重新渲染。
- 第四轮独立实测：后端 **100/100（204.007s）** + 前端 typecheck/build；Rust **8/8**；9 组对抗/回归探针通过；UI smoke 18 图、Generation 5 图、P6 remediation **4/4**（每次 6 图）；`A11Y_UI_OK`；内存堆 +314,900 B、rAF 66/66 最终 0；性能 render 15.295s、compose 3.5s、峰值 RSS 80.6MB；`package_verify --smoke`、严格签名、清理与无孤儿进程通过。
- R4-01～R4-06 后续生产加固范围：缓存 events/Godot 报告内容完整性；安装器切停与 `.previous` 事务边界；P3 并发与目录交换/逐帧校验；发布/outbox CAS、P5 全动作轮轴与 profile 快照；前端异步错误/快捷键/48dp 残余；SPDX token 级校验、npm/Cargo 许可证据与包内绝对路径/shebang 卫生。ad-hoc 包不得作为对外 Gatekeeper 分发物。
- 未测边界保持：真实 Ark/fal 付费单件、正式复杂 GLB/人工美术审核、Tauri 原生桌面逐按钮人工验收、Retina 2×/长时浸泡/GPU 独立显存。

## 第三轮监督整改与最终隔离复验（历史开发证据）

- 已读取 `.supervision/HANDOFF_ROUND3.md`、`ROUND3_ISSUES.md` 及第三轮探针；未修改 `.supervision/`、未自行关闭问题、未 commit/push。
- R3-01～R3-13 整改摘要：最终 Release/安装与工作树后端 30/30 文件哈希一致；`install_app.sh` 备份就绪前不触碰旧 App，staging/rename/最终校验故障注入 7/7 保留旧版；渲染缓存命中前校验 record/manifest/quality/Godot/profile/路径/全部文件与帧 SHA-256/bytes，失败淘汰重渲染；P3 时间轴重跑 Godot、遮罩 staging 验证后原子替换并可回滚；P5 pose/轮轴/空 wheels/组合事务；P6 Generation 上传/分组可观察完成态、P6 连续 4/4；per-asset 发布锁/CAS、唯一临时文件+fsync、aborted outbox 禁止重启自动发布；action 缓存纳入 manual/source 元数据并校验保护逻辑；外部装备替换/旧 id 别名/派生 manifest/glTF 扩展索引严格校验；模板音效统一同步并硬失败；Cargo 377 个锁定 crate 离线许可与验证器阻断；前端 KeepAlive/资源清理、saving Undo、Generation 初始化/拆并锁、48dp/inert/键盘/Toast/Settings 错误处理；`subprocess_env` 拒绝 `FAL_KEY` 等敏感变量。
- 在全新隔离副本 `/tmp/was_round3_isolated_20261226_a`（重建 CPython 3.13.16 venv + `npm ci`）实测：后端 **100/100（198.737s）** + 前端 typecheck/build；Rust **8/8**；监督探针 **9/9**；Cargo 许可 **16/16**；安装回滚 **7/7**；源码/包同步自测 **4/4** 且 **30/30** 匹配；`UI_SMOKE_OK` 18 截图/0 错误；`FRONTEND_REMEDIATION_UI_OK` 480px 13 路由/0 错误；`GENERATION_UI_REGRESSION_OK` 5 截图/0 错误；`P6_REMEDIATION_UI_OK` **4/4**（每次 6 截图/0 错误）；`A11Y_UI_OK`；`MEMORY_PROBE_OK` 堆 +313,072 B、RAF 65/65 最终 0、blob 5/5；性能探针 8×12×2 渲染 15.363s、峰值 RSS 80.6MB；隔离 Release 85.16 MiB/92M、2382 文件/98 Mach-O/514 SBOM/377 Cargo crates，严格签名/迁移启动/临时安装/清理通过。
- 主工作区 Release 与 `~/Applications/Warfire Asset Studio.app` 已按最终源码重建/安装并保留 `.previous`；`package_cleanup.py --all --verify-none` found=0/residual=0，目标端口无监听；工作树、Release、安装包后端 30/30 文件 SHA-256 一致（`generation.py=402dd04d…d3888e5`）。
- **第三轮交付时点边界**：真实 Ark/fal 付费单件、正式复杂 GLB/人工美术审核、Tauri 原生桌面窗口逐项人工体验、长时间浸泡/Retina 2×/GPU 独立显存未执行；当时 R3-01～R3-13 待独立复验，后续由第四轮关闭 R3-01/02/03 并转列 R4-01～R4-06 非阻断加固。此前第二轮章节的 85 tests/82.18 MiB/1733 files 等为历史记录。

## 第二轮监督整改与最终隔离复验（2026-12-26，待独立复验）

- 本轮已读取 `.supervision/HANDOFF_ROUND2.md`、`ROUND2_ISSUES.md` 与对应探针；未修改 `.supervision/`，未 commit/push，未自行关闭任何监督问题。
- 已完成 SUP2-01～10 与 WAS 残余整改（详见 `.development/FIX_LOG.md` 第二轮表格）：action socket 缓存依赖、running 取消原子/恢复、语义 manifest 与 glTF 全量索引、外部装备持久化、发布 outbox/指针一致性、P3 原子时间轴与真实 Godot 音视频、P4 fal 队列/确认 nonce/闸门/退避、P5 真实骑手动作与 evaluator、P6 initializeStore/拆并组最终态等待/多标签隔离/动态 KeepAlive、子进程 env 白名单、A11y 与模板重播种、文档口径修正。
- 在全新隔离副本 `/tmp/was_round2_isolated_20261226_a`（重建 CPython 3.13.16 venv + `npm ci`）实测：后端 **85/85（172.150s）** + 前端 typecheck/build；Rust **8/8**；监督探针 **8/8**；`UI_SMOKE_OK` 18 截图/0 错误；`FRONTEND_REMEDIATION_UI_OK` 13 路由@480px/0 错误；`P6_REMEDIATION_UI_OK` **2/2**（各 6 截图/0 错误）；`MEMORY_PROBE_OK`（堆 +332,868 B、循环 61/61、活跃 0、blob 5/5）；性能探针（8×12×2 渲染 15.667s、峰值 RSS 80.2MB、四窗 16.7ms/约60fps）；`A11Y_UI_OK`；Release 82.18 MiB/87M、1733 文件/98 Mach-O/514 SBOM、严格签名、迁移启动与临时安装/清理通过。
- 最终包已安装到 `~/Applications/Warfire Asset Studio.app`（保留 `.previous`）；`package_cleanup --all --verify-none` found=0/residual=0，目标端口无监听。
- **未执行**：真实 Ark/fal 付费单件、正式复杂 GLB/人工美术审核、Tauri 原生桌面窗口人工逐项验收、长时间浸泡/Retina 2×、监督独立复验。以下首轮记录中的 61 tests、64.15 MiB、KeepAlive max=8 等为历史快照，已被本节取代。

## 首轮监督整改状态（2026-12-26，待独立复验）

- 已读取 `.supervision/HANDOFF.md` 与 `.supervision/ISSUES.md`，未修改 `.supervision/`，未自行关闭任何监督问题。
- 已修复并开发自测：WAS-001 父版本内容哈希缓存、WAS-002 批量装备合并/清除、WAS-003 顶栏假保存、WAS-004 排队取消状态同步、WAS-005 原子批量更新、WAS-006 显式版本严格解析、WAS-007 损坏清单阻断、WAS-008 畸形 GLB 受控拒绝、WAS-009 节点世界变换包围盒、WAS-010 禁用假控件、WAS-011 生命周期/资源释放、WAS-012 语义主题与 480 窄窗、WAS-013 可恢复发布、WAS-014 候选预览隔离、WAS-015 版本提升/回滚审计与前端入口、WAS-016 公开健康检查、WAS-017 令牌传递/一次性 WebSocket 票据/构建卫生、WAS-018 模板单一事实源与可选工具真实探测。
- 以上是开发方自测结论，不是监督关闭记录；状态统一为 **OPEN / 待监督独立复验**。详细修复与证据见 `.development/FIX_LOG.md`。

## P0 记录（2026-12-25）

- 已完整读取 `WarfireAssetStudio/`（README、START_CODEX、docs、ui specs/13 张图、contracts、baseline、examples、tests）。
- 已执行：`tests/offline.py` 通过（`OFFLINE_OK | UI 13 | GLB 7+2 | payload contract | batch fixture`）；`tests/engine.py` 通过 `MANNEQUIN_OK`（18 骨/18 bind/`elbow_test`，右前臂约 65°）；`game/godot/tests/run_art_pipeline_tests.gd` 通过 3932 checks。
- 已发现既有基线问题：`tools/ci.sh quick` 在 `check_p1d_age_budget` 缺 `tools/fixtures/p1d_age_budget_scenario.json`；根 `.venv` 缺 numpy 导致旧 `tools/art_pipeline/test_art_pipeline.py` 无法运行；不阻塞本 App，已记录。
- 交接包 `SHA256SUMS` 仅 `START_CODEX.md` 因负责人写入绝对路径而失配，未覆盖该文件。

## P1 基线记录（2026-12-26，待独立复验）

### 已交付

- 本地 FastAPI + WebSocket 控制面（仅 `127.0.0.1`、随机会话令牌、Bearer/Origin 校验）；SQLite 持久化资产、版本、任务、事件、设置与资源库。
- 纯标准库 GLB 检查器：文件头/分块/accessor 边界、顶点有限性、焊接拓扑/边界边/非流形/退化面、法线、材质/贴图、尺度/贴地、骨骼/权重/未绑定顶点、动画时长。
- Blender 5.3.1 后台绑定适配器：按包络映射 18 骨标准模板、自动权重、Top-4 归一化、未绑定顶点阻断、`elbow_test` 动作（0s 0° → 0.5s 65° → 1s 0°）、实际变形评估、保存可编辑 `.blend` 与新 GLB；原件不覆盖。
- 既有绑定/动画 GLB 默认复用且字节不变；静态建筑/环境自动跳过绑定与动作，支持一方向静态导出。
- Godot 4.8 真实导入/实例化验证：临时工程导入 GLB、禁用动画优化复验 18 骨/18 bind/`elbow_test` 0.5s 65°±0.5°；校验失败阻断新版本发布。
- 任务器：独立队列线程、断点检查点、失败隔离、重试累加 attempt、内容哈希缓存、增量复用、取消、队列暂停、重启中断标记；版本只增不改。
- Vue 3 + TypeScript + Three.js 中文工作台：标题/标签/导航骨架、资产库、模型检查、骨骼绑定、动画、渲染导出、任务中心、系统设置及真实 Three.js 预览；其余高级页明确标注阶段状态。
- Tauri 2 桌面壳：单 Python sidecar 进程组，随机端口/令牌，关闭确认弹窗（后台继续运行 / 终止任务并退出），窗口恢复，最小能力与 CSP。
- 资源模板配置 `resources/templates.json`、统一 CLI、开发/构建/测试脚本与 `README.md`。

### 实际验证

- 后端 P1 端到端：`apps/warfire_asset_studio/scripts/run_tests.sh` → **9/9 通过**（30.7s）；覆盖静态人偶完整绑定/导出/Godot、已有绑定跳过重绑并保留字节、带贴图已有动画基线、静态建筑旁路、版本递增、缓存命中、Godot 失败后检查点恢复重试不重复发布、损坏 GLB 拒绝、开放边告警。
- 前端：`vue-tsc --noEmit` 与 Vite 生产构建通过（92 modules；Three.js 单 chunk >500KB 为已知非阻断警告）。
- UI 真实浏览器冒烟：`tests/ui_smoke.py` → `UI_SMOKE_OK`，零浏览器错误；真实导入 `mannequin_static.glb`、检查、绑定、播放、八方向预览、导出、任务中心、设置；截图位于 `build/warfire_asset_studio_ui/screens/`（01/03/06/08/10/11/13）。
- CLI 冒烟：导入 `mannequin_static.glb` → `run rig` → `version=v0002`、`godot=True`。
- Tauri：`cargo test` 2/2 通过；`cargo check` 通过；debug `.app` 构建并真实启动，验证 close 弹窗、“后台继续运行”后 sidecar 存活与窗口恢复、“终止任务并退出”后进程/端口清理。
- P0 复用检查：`tests/offline.py`、`tests/engine.py`、既有 Godot 美术测试通过（详见上文）。

### 已知问题 / 未验证（P1 边界）

- UniRig/Kimodo 未安装；TRELLIS.2 按约束不在 MacBook 安装；当前使用模板 + Blender 自动权重降级，不宣称外部 Provider 推理可用。
- 外部付费建模未调用（P4 范围；开发/测试禁止真实付费请求）。
- 正式体量复杂资产（四足/骑乘/战车/机械）与人工美术审核未验收；样例资产 `formal_gameplay_asset=false`。
- 既有 `tools/ci.sh quick` 在缺失旧 fixture 处提前退出，不能宣称仓库全量 quick 通过。
- Tauri 当前为本地 ad-hoc/开发构建，未做 Developer ID 签名与公证（本项目只需要本机使用）。
- P2–P6 尚未完成；各阶段完成后在此逐项补充实测证据。

## P2 整改记录（2026-12-26，待独立复验）

- 后端：批量快照/预检/冻结、三步骤显式开关、单行覆盖与锁定、单位/文明模板解析与歧义阻断、首件独立预览、缓存复用正式执行、失败行检查点重试、`row-rounds` 单行新轮次、同资产版本写入串行保护。
- 装备：SQLite 装配草稿与不可变装配记录；内置 8 件项目自有 procedural fixture（明确 `development_fixture`），左右手/剑鞘/背/腰挂点校验；真实静态装备 GLB 路径导入分支；Blender 刚性 100% 权重跟随与 follow-check；Godot `skin` 模式真实导入；替换显示旧件、不允许盾牌挂武器位。
- 动作：动作库 `elbow_test/idle/walk/attack/block/draw_weapon`；Blender 多动作生成与导出；动作策略 `only_missing/keep/replace`；手工片段保护；`attack_peak` 与 `socket_switch` 事件写入 manifest；72% 缩放骨架复用同一动作通过 Godot。
- 前端：01 资产库跨筛选勾选持久化并进入 09；04 装备挂点真实拖放/局部变换/保存/应用；09 服务端预检计数、三步骤、行覆盖、预览/执行/重试；12 双视口独立资产+版本选择、镜头轨道同步、播放时间轴与保存对比组。
- 测试：`test_p2_batch.py` 6 项通过（含 batch.json 6/5/3/2/1、排除保持、QA10 指纹只影响单行、首件缓存不重复版本、失败行只补失败阶段、不同身高动作复用、剑鞘挂点与事件）；扩展 `ui_smoke.py` 真实完成 01→09 预览执行→04→12，输出 `04_equipment.png`、`09_batch.png`、`12_compare.png`，零浏览器错误。

## P3 既有实现记录（2026-12-26，进行中/待复验）

- 实现可复用的 Blender 批渲染器 `render_sprites.py`：复用 `tools/art_pipeline/blender_batch_render/camera_rig.py` 的正交相机（Yaw 45°/Elevation 30°）、主光+冷补光+背光、AgX、透明背景；支持 8 方向、12 FPS、Beauty+同位灰度遮罩双通道。
- 使用 Pillow + 既有 `tools/art_pipeline/atlas_builder/build_atlases.py` 完成自动裁切、统一缩放/锚点、图集/遮罩图集打包和机器质量门禁；动态 1s 循环验证 96 帧 + 96 遮罩帧（各 8×12 单元格），静态建筑验证 1 方向 1 帧。
- 遮罩语义：灰度 RGB（白=全染、黑=禁染、灰=过渡）× 覆盖 Alpha；Godot 4.8 验收场景真实导入图集并验证 96 单元格、12fps 循环帧映射、暂停/逐帧、八方向、8 阵营色共享图集、事件单次触发与锚点。
- 前端：08 图集/遮罩预览与独立输出选择、07 灰度遮罩像素编辑/50 步撤销重做并重打包保存、06 音效/事件时间轴真实持久化与本地 WAV 试听，事件条支持指针拖拽及键盘微调；仅改音效同步 manifest，不重建图集。
- 实测：P3 后端 2 项测试通过（动态 96 帧含遮罩编辑/事件同步/缓存；静态 1 帧含失败重试只重跑 Godot 门禁不重渲染）；UI 冒烟产出 `07_team_color.png`、`08_export_atlas.png`、更新后的 `06_animation.png`。

## P4 模拟与闸门记录（2026-12-26，待复验）

- 新增独立生成域表（groups/references/batches/items/remote_refs/events），默认 `simulated`、`auto_resubmit=false`、`dispatch_attempt<=1`；不复用本地 Blender 任务的重试语义。
- 统一 Provider 契约：交接包 Rodin/TRELLIS.2 + 新增**火山引擎 Hyper3D Gen2**（Ark 接入点 `ep-20261226002922-4wkgv`）适配器。付费边界收紧为仅参考图 → 静态 GLB（至少 1 张，纯文字拒绝）；Ark 请求体按 `model + content[text,image_url...]` 构建；新增公网 HTTPS 参考图 URL 入口（SSRF 公网校验、20MB 上限、本地副本；live 请求优先使用原始 HTTPS `image_url`，本地上传才回退 `data:` URL）。查询不信任 DB 中的任意状态 URL，结果下载实现为仅 HTTPS 公网地址、无 Bearer 转发、流式限长与哈希校验。**ARK_API_KEY 仅从运行环境读取，未写入仓库/SQLite/日志/API；开发与自动测试未发出任何真实 Ark/fal 请求。**
- 实现草稿/多视角上传排序/预检/幂等提交/本地模拟传输/严格 GLB+贴图质检/隔离失败候选生成 `generation_download` 版本（`formal_gameplay_asset=false`、人工审核 pending）；切换 Provider 不清空提示词、图片与姿势草稿。
- 防重恢复：重复 Idempotency-Key 返回同批次；提交超时进入「提交结果未知」禁止自动重发；已保存 remote_id 后重启只查询/下载原任务；下载失败仅重新下载同一结果；真实 Ark 调用被 `WAS_ALLOW_PAID_GENERATION=1` + 当次用户确认双重闸门阻塞（当前未实测）。
- 前端 02 AI 建模、11 系统设置、10 任务中心均接入真实 Provider/组/参考图/确认清单/模拟状态；任务中心仅提供取消/仅重新下载/打开检查，未知状态无重发按钮。
- 实测：P4 后端 6/6 测试通过（新增 Ark 请求体/HTTPS 参考图 URL/规范化查询/安全下载/纯文字拒绝的无网络回归）；完整 UI 冒烟新增 02 生成组→确认清单→本地模拟→可进入检查，共 14 张真实截图且零浏览器错误。真实 Ark 单件与 `data:` 图片上传格式仍未实测。

## P5 开发夹具路线记录（2026-12-26，待复验）

- 模板/资源：新增独立 `standard_quadruped_14` 四足模板（root/spine/neck/head/腿尾，共 14 骨，无 humanoid hips/arm）与 `vehicle_chassis_4`（root/chassis/wheel_L/wheel_R），四足动作 `quadruped_idle/quadruped_walk`、车辆动作 `chariot_idle/chariot_roll` 与人形动作库分离；资源库新增夹具元数据。
- 开发夹具：可复现 Blender 脚本生成 horse/elephant/chariot GLB（明确 `development_fixture`，非正式美术）；注册独立骑手夹具；战马 1 座、战象 2 座、战车 2 座 + 两轮轴；象鼻自动控制明确列为未承诺边界。
- 组合能力：同一骑手可分别创建战马/战象/战车组合；组合只引用不可变资产版本，不修改骑手/坐骑/车辆源 GLB；每组合最多 2 名乘员，第三名与重复占座/超过座位数均被后端拒绝；不同组合座位/姿态独立保存。
- 合成链路：Blender `compose_mount.py` 将骑手定位到座位骨骼并保留独立骨骼/蒙皮与上身动作，强制抑制 root/hips 位移动画；战车保留独立轮轴骨骼动作；报告记录座位世界坐标与 `root_motion_suppressed/duplicate_root_motion=false`。
- 验证：Godot 4.8 对组合 GLB 做真实导入，校验多网格、骨骼（根/hips）、骑手动作、座位元数据、轮轴骨骼与骑手 zero root-translation tracks；3 项 P5 测试通过；UI 05 完成车型选择、双人座位、满员提示、保存与合成预览，截图 `05_mounts.png`。

## P6 内部包基线记录（2026-12-26，第一轮历史，已被第二轮结果取代）

- 交付形态：首轮整改后 Release Tauri `.app` 重新构建成功（63.92 MiB / 磁盘约 69M，构建脚本清除 `VITE_WAS_*` 并确认生产包不含开发令牌），把后端源码、隔离 `.venv`、模板/夹具/音效/Godot 验收资源、交接契约和 `tools/art_pipeline` 复用脚本打包进 `Contents/Resources/was/`；sidecar 优先解析包内资源，安装版默认工作区迁至 `~/Library/Application Support/Warfire Asset Studio/workspace`（可由环境变量覆盖）。已重新安装到 `~/Applications/Warfire Asset Studio.app`；安装版本轮桌面启动/关闭交互仍待人工复验。
- 可用性/状态：工具环境页支持经确认后配置 Blender/Godot 可执行路径与 UniRig/Kimodo 清单路径，保存后重检并仅影响后续新启动任务；App 关闭确认弹窗（后台继续/终止并退出）已验证；通用标签守卫已覆盖动画事件、Settings 默认值、TeamColor 遮罩、Equipment 装配、Mounts 组合与 Batch 行覆盖，支持未保存标记及保存/放弃/取消关闭弹窗；KeepAlive 最多缓存 8 个视图、停用离屏渲染循环并在返回时恢复镜头/时间轴/草稿状态；资产标签记录上次步骤；全局帮助按钮支持 focus → Enter 打开 → Esc 关闭并焦点返回。
- 视觉/主题/尺寸：13 页真实截图（`build/warfire_asset_studio_ui/screens/`）、浅色主题截图、1280×800 / 1440×900 / 1920×1080 视口溢出检查通过；所有页面中文化，未用整页静态截图冒充功能。
- 测试/性能/文档：首轮整改后后端全量 57 项 unittest 通过；前端 typecheck/build 通过；真实浏览器整改专项（480px/浅色/生命周期/一次性 WebSocket 票据/版本回滚）、完整 `ui_smoke.py` 与 5 标签 ×20 次 `memory_probe.py` 均通过（JS 堆 +443,808 bytes，循环 61/61，最终活跃 0，blob 5/5，浏览器错误 0）；Tauri Rust 单测 3/3 通过并重新构建内部 `.app`；性能探针与历史验收记录保留在 `PERFORMANCE.md`、`QA_RESULTS.md` / `acceptance_results.csv`，GPU VRAM/真实付费/正式美术与人工 GUI 仍待验收。

## P6 验收缺口补齐（2026-12-26，第一轮历史，已被第二轮结果取代）

- **资产库批量导入（WAS-003 验收行）**：新增 `webkitdirectory + multiple` 文件夹选择、多 GLB 选择与目录递归拖放；逐个真实上传、显示进度/失败明细，成功后刷新资产并合并进批量选择。真实浏览器 2 文件导入后底部显示“批量制作 2 项”。
- **AI 建模参考图整理（WAS-006 验收行）**：按目录/文件名/中英文视图后缀自动归并并规范 `view_label`；支持参考图勾选拆分到新组、合并到目标组（真实复制校验后清理原引用）；拼版切分使用浏览器 Canvas 真实预览 2×2 切片，只有点击确认才上传 4 个切片，整张拼版不冒充单图上传。
- **手工权重笔刷（WAS-009 验收行）**：GlbViewer 增加真实三维射线拾取和笔刷光标；支持增加/减少/平滑、半径/强度、落笔、本地撤销/重做、500 笔上限和未保存守卫。`edit_weights.py` 在 Blender 中对世界空间球形笔刷范围内顶点实际改权重，随后强制 Top-4/归一化/未绑定顶点阻断与 25°变形复检；候选预览不改变 latest，确认后复用候选发布并播放 `elbow_test`。
- **收剑父级切换烘焙（WAS-012 验收行）**：`apply_actions.py` 为待切换装备建立 `WAS_Bake_*` 辅助骨并在每个动作中烘焙轨迹；普通动作继续跟手，`draw_weapon` 在切换帧保持世界姿态后逐帧对齐 `sheath.R`。同时修复 Blender 多动作导出时未动画骨骼残留上一动作姿态的问题（为每个动作补默认 rest 通道）。独立 Blender 重导入验证切换帧误差约 5×10⁻⁷、其他动作跟手误差约 2×10⁻⁷。
- **网格修复与安全减面（WAS-039 验收行）**：新增 `mesh_repair.py`/`mesh_repair` 任务：闭孔填补、法线重算、Decimate 安全减面，输出前后拓扑、材质/UV/蒙皮检查与贴图重检提示；未确认前只写 candidate。真实回归破洞边界边 4→0，5500 级人偶减面 5504→3026 三角面且 Godot 验证通过。
- **四窗对照与性能降级（WAS-036 验收行）**：Compare 重做为真实 2/4 窗、A–D 独立资产/版本、统一方向和镜头/播放、最大活动高度真实比例；四窗用真实 `requestAnimationFrame` 滑窗采样，连续两窗平均帧耗时 >50ms 自动降回双窗，保留 C/D 选择并可恢复。本机 Apple M5 ANGLE Metal 实测 16.7ms/约60fps（74 帧样本）。
- **性能与资源证据（WAS-049 验收行）**：`memory_probe.py` 补充硬件/统一内存、视口、Chrome/后端进程组 RSS 与切换延迟。5 标签×20 次实测 JS 堆 +513,116 bytes、Chrome RSS +11.88 MB（共享页可能重复计）、切换平均 28.56ms、循环 61/61 最终 0、音频 0/0、blob 5/5、浏览器错误 0；Chrome 沙箱不暴露独立 GPU 显存分配，仍不宣称长时间浸泡或 Retina 2× 压力已完成。
- **最终验证与安装包**：`run_tests.sh` 后端 61 tests OK（106.751s）+ Vue typecheck/Vite build；`UI_SMOKE_OK`、`FRONTEND_REMEDIATION_UI_OK`、`P6_REMEDIATION_UI_OK`；最终 Release 64.15 MiB / 磁盘 71M，已重装到 `~/Applications/Warfire Asset Studio.app`，安装副本可导入新后端脚本。所有监督问题仍为 OPEN，等待独立复验。


## SUP2 打包与运行态安全整改（2026-12-26，第一轮历史；最终数据见顶部第二轮）

- Release 已从 Homebrew `.venv` 改为固定 `python-build-standalone` release `20261215` / CPython `3.13.18` 与 24 个固定 SHA-256 wheel 的自包含载荷（`scripts/package_runtime_lock.json`）；删去 `.venv`、`pyvenv.cfg`、测试、`__pycache__`、字节码与 `.DS_Store`，bundle 约 82.16 MiB / 磁盘 87M。
- `build_app.sh` 强制 `npm ci`、Cargo `--locked`、干净资源 override、由内到外 ad-hoc 签名与 `codesign --verify --deep --strict`；`install_app.sh` 对源包/staging/最终副本强制验签，失败回滚旧版本，不再用 `|| true` 吞签错；临时目标连续两次安装、最终校验故障注入回滚均通过。
- `sidecar.rs` 使用最小环境白名单、令牌只走 `WAS_API_TOKEN`（argv/日志不含）、`WAS_PARENT_PID`、`PYTHONDONTWRITEBYTECODE=1` 与进程组回收；`package_cleanup.py` 只匹配 Python + 精确模块签名，验证了 PPID=1 清理、workspace 定向清理、无关 Python 存活与父进程退出后的后端自动回收。
- 包内已有 `SBOM.spdx.json`、`PACKAGE_MANIFEST.json`、`THIRD_PARTY_NOTICES.md`、`licenses/` 与 `package-locks/`；`package_verify.py --smoke` 在复制到新路径的载荷上以最小环境启动真实后端并通过 health 检查。详细说明见 [PACKAGING.md](PACKAGING.md)。
- 未修改 `.supervision/`，未自行关闭任何监督问题；SUP2-01/02/09 与最终 `~/Applications` 重装、完整 61+ 后端/前端/Rust/UI 隔离复跑仍待主代理与监督者独立复验。主代理已在后端接入 `subprocess_env.py` 清理 Blender/Godot 子进程环境，打包侧不修改后端 Python 文件。

## 启动与验证方式

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
# 后端
apps/warfire_asset_studio/scripts/run_backend.sh
# 前端开发
apps/warfire_asset_studio/scripts/run_frontend.sh
# 端到端测试 + 前端类型/构建
apps/warfire_asset_studio/scripts/run_tests.sh
# 桌面 App（debug|release）
apps/warfire_asset_studio/scripts/build_app.sh debug
# 独立 CLI
apps/warfire_asset_studio/scripts/warfire-asset-studio --help
```

## 当前未解决 / 待人工验收项

1. 真实 Ark Hyper3D Gen2 / fal 计费单件调用尚未在开发/测试阶段触发执行；当前完成离线契约、模拟集成、安全闸门与 Ark 无网络协议/下载回归。ARK_API_KEY 未写入项目，真实 Ark 单件及 `data:` 图片上传兼容性仍待用户在界面主动确认后验收。
2. UniRig/Kimodo/TRELLIS.2 本机权重与推理不可用，继续使用免费 Blender 模板/库/渲染降级；外部 Provider 不影响已有本地核心路线。
3. 上述新功能的真实 Chrome 自动化已通过；Tauri `WKWebView` 原生文件夹选择器、桌面窗口逐按钮体验和关闭确认弹窗仍待项目负责人人工验收。
4. Apple Silicon 统一内存/进程组 RSS/JS 堆与四窗实帧已记录；Chrome 不暴露独立 GPU 显存分配，Retina 2× 全页压力与长时间浸泡未测。
5. 四足/战象/战车及人形样例均为开发夹具或非正式验收资产；人工美术审核 pending，未写入正式 Godot 游戏资源目录。
6. macOS 包为本机内部 ad-hoc 签名，不做上架/公证。
