# Warfire Asset Studio · 开发反馈进度

> 本文件由开发执行方维护，不替代监督者目录 `.supervision/`，也不由开发方关闭监督问题。
> 最近更新：2026-12-31（第十一轮收尾批次 2：统一前置条件 + 批量恢复；保留批次 0/0.1/1 全部未提交改动；本批整改中/待监督独立复验，不自行关闭；R10-18-R1、R10-19 已由监督方独立复验通过/关闭；完整 **249/249 OK（684.759s，0 skipped）**，前端 vue-tsc 通过、Vite **108 modules / 1.14s**；未 commit/push、未改 `.supervision/`、未改用户原始 GLB）




### 第十一轮收尾批次 2：统一前置条件 + 批量恢复（2026-12-31，整改中 / 待监督独立复验）

- **基线与范围**：在 `Age-of-Warfire-was-batch0` / `was-final-audit-batch0`（HEAD `8597122`）保留批次 0/0.1/1 的全部未提交改动；本批只做统一前置判定、批量恢复/重试、真实 Mac 验证和相关文档同步，不扩展到自动绑骨精度、异构骨架、动作精修、渲染图集或骑乘修复。未 commit/push、未改 `.supervision/`、未改用户原始 GLB、未调用收费 API/上传资产/安装 TRELLIS.2。
- **唯一权威判定**：`batch.operation_precondition()` / `precondition_bundle()` 成为单件 API、pipeline、batch 与恢复任务共用的服务端决定；覆盖源版本缺失/换版失效、资产类别、终态 multi-armature（同 armature 多 skin 保持 pending/recovery）、无骨架/未绑定顶点、candidate/pending、estimated 未确认、`was_bone_rest` 缺失/签名/哈希不符、损坏 manifest/引用缺失、空选择、未知/错配动作、无轨道/错 joint/错模板、缺装备挂点和畸形参数。API 无效请求在创建 job 与 Blender 前返回 409（带 `X-WAS-Precondition-Code`），job/版本/latest/pointer/cache 不变化。
- **工具门禁**：`inspect`、导入和浏览不触发 Blender/Godot；`static_export` 只要求 Godot；动态制作作业继续要求 Blender 5.3.1 + Godot 4.8（未验证版本仍 blocked）；批量行只在真有变更时检查工具。`default_rig_template_id()` 为人形/坐骑/车辆路线选择兼容模板并与 API bundle 共用。
- **批量恢复/重试**：`recompute_snapshot` / `plan_jobs` / `retry_row` / `assert_batch_item_precondition` 统一重算前置、保留 failed 行待显式重试、按 rig/equip/action 阶段指纹过滤检查点（只失效变更阶段及下游）、`recover_interrupted_jobs()` 原子同步 job/batch row/counts；候选、estimated、换版、损坏缓存、取消和中断均不重复发布或覆盖人工确认/手工动作。
- **UI**：`workflow.ts` 不再在本地复制 rig/action 判定；Rigging/Equipment/Animation/Inspect/Batch/Tasks 消费服务端 `asset.preconditions`、`row.precheck/recovery` 和 `job.retry_precondition`，无效主按钮禁用并显示最直接原因与唯一恢复入口；`loadAssets` 修复了恢复选中资产时跳过详情请求的问题。
- **红→绿**：批次 2 新增 6 个测试方法在冻结批次 1 快照上 `Ran 6 tests in 1.495s — FAILED (failures=1, errors=5)`（API 无 `preconditions`、无 `operation_precondition`/`retry_precondition`/`precondition_bundle`、检查点过滤失败）；修复后同一组 `Ran 6 tests in 5.785s — OK`。完整 `apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 249 tests in 684.759s — OK（0 skipped）**，前端 `vue-tsc` 通过、Vite **108 modules / 1.14s**。
- **真实 Mac/Chrome**：`round11_batch2_recovery_probe.py`（Blender 5.3.1 + Godot 4.8，真实 API/批量/Blender/Godot）→ `ROUND11_BATCH2_REAL_PROBE_OK`：六行 5/1、排除罗马后 ready 3→2 且换模板仍排除；华夏换剑单行发布 v0002/v0003，保留 `elbow_test`+`idle` 且其余行/指针不变；玛雅受控失败后补盾仅重试该行、attempt 2、仅 1 个 equip 版本；阶段边界取消/重启中断均可重试且不重复版本；损坏缓存 `cache_hit=false` 并发布 v0003，旧快照 `source_version_superseded` 409。`round11_batch2_precondition_ui.py` → `ROUND11_BATCH2_PRECONDITION_UI_OK`；`ui_smoke.py` → `UI_SMOKE_OK`（18 屏、6 cards、0 browser error）。
- **文档口径**：`apps/warfire_asset_studio/README.md` 当前边界已更新为 R10-02/03/11/13/17/18-R1/19 由监督关闭、后续收尾按计划推进；`.development/TEST_RESULTS.md` 安装副本摘要已统一注明规范 `package_verify` 算法（`d17eb8...`）与旧安装探针摘要 `adefe8...` 的历史口径。
- **状态与边界**：本批全部项目为**整改中/待监督独立复验**；R10-18-R1、R10-19 按监督方结论记已关闭。未实机 Blender 4.3.2、未调用收费 API/长时压测、未做正式复杂美术/人工 GUI 逐项验收、对外分发合规暂缓；等待监督方独立复验后再关闭批次 2。

> 历史口径说明：以下“第十一轮收尾批次 1”记录为当轮开发自测状态；R10-18-R1、R10-19 后续已由监督方独立复验通过/关闭，历史行保留不删改。

### 第十一轮收尾批次 1：R10-18-R1 + R10-19（2026-12-30，整改中 / 待监督独立复验）

- **基线与范围**：在 `Age-of-Warfire-was-batch0` / `was-final-audit-batch0`（HEAD `8597122`）上保留批次 0 的 43 文件与批次 0.1 的 `test_p2_batch.py` 修复，未另起基线、未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- **R10-18-R1（S2）**：`glb_inspect.py` 不再仅按 `binding_mode=multi_skin + rest_metadata=missing` 判终态；新增对已引用 skin 的 joint 节点集合判定，只有 union 存在主 skin 之外的独立 joint 节点才置 `terminal_multi_skin_assembly=true`。同 armature 全量/子集多 skin metadata-free 输入继续走 infer/recovery，产生 `estimated=true/pending` 候选且 latest 不变，人工确认后可派生；真实多 armature 组合和 R10-03 重名不同 node/重复 joint/额外节点负例继续在 Blender 前拒绝。
- **R10-19（S2）**：`subprocess_env.py` 新增统一 `blender_script_command()`，在 `pipeline.py` 的 `_run_blender_adapter`、`blender_bind`、`extract_rest_record` 调用和 `mounts.py` 的 `_run_blender` 中统一插入 `--python-expr "import sys; sys.dont_write_bytecode=True"`（位于 `--python` 之前）；10 个 Blender 适配器在本地 import/`spec.loader.exec_module` 前设置 `sys.dont_write_bytecode=True`。`package_verify.py --smoke` 改为复制完整 `.app` 到临时目录，使用包内 `mannequin_static.glb` 真实执行 bundled backend 的 rig 任务（Blender 5.3.1 + Godot 4.8），校验任务成功、bundle 文件集合/哈希不变、0 个 `__pycache__`/`.pyc`、strict codesign 与 `verify_tree` 仍通过；`build_app.sh` 在 release 的预发布和 dist 发布阶段都执行该 smoke。
- **红→绿**：R10-18 修复前 `Ran 2 tests in 1.900s — FAILED (failures=3)`（同骨架子集/全量被误判终态、API 候选路径失败），修复后 `Ran 2 tests in 14.484s — OK`；R10-19 修复前 `Ran 6 tests in 0.697s — FAILED (failures=11, errors=3)`（共享命令/4 个调用点/10 个 adapter 顶部防护红），修复后 `Ran 6 tests in 1.084s — OK`；R10-03/R10-11 等相关兼容定向 `Ran 3 tests in 4.943s — OK`。
- **全量/真实流程**：`apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 243 tests in 700.115s — OK（0 skipped）**，Vue typecheck 通过，Vite build **108 modules / 1.12s**；真实 Chrome `ui_smoke.py` → `UI_SMOKE_OK`（18 屏，0 browser error）；真实 Blender 5.3.1 + Godot 4.8 `round10_rest_roundtrip_probe.py` → `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，未动端点/共享间隙 0.0m，elbow_test+idle）。
- **打包/安装**：`build_app.sh release` → `WAS_BUNDLE_VERIFY_OK files=2406 macho=98 symlinks=0 sbom_packages=514 bytes=90773011`、`WAS_RELOCATED_BLENDER_BIND_OK files=2406 digest=d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177 pycache=0`、`WAS_RELOCATED_SMOKE_OK`；安装到 `~/Applications/Warfire Asset Studio.app`（92M，严格 codesign），安装副本内真实 rig 任务成功（`v0002`、`reused_existing_rig=false`、`godot_ok=true`）且任务前后 2406 files / digest 不变、0 pyc；源码→Release→安装后端 **35/35** 一致；用户两份 GLB SHA 仍为 `31ba6714…efe8` / `22699fb8…1291`。
- **状态与边界**：**R10-18-R1、R10-19 保持整改中/待监督独立复验**，不自行关闭；R10-02/R10-03/R10-11/R10-13/R10-17 已关闭项保持关闭。未验证项：打包 smoke 在 `.app` 内实际执行 bind 路径；`bone_edit`/`extract_rest_record`/render 的 bundle 内迁移任务未单独执行（其命令构造和 adapter 顶部防护由自动单测覆盖）；未调用收费 API/上传资产/TRELLIS.2、未安装外部权重、未实机 Blender 4.3.2、未做长时压测/正式复杂美术人工验收、未做 Developer ID/公证；内部 ad-hoc 包仅本机使用。

### 第十轮最终复验（Final Audit）后续整改（2026-12-29，整改中 / 待监督独立复验）

- 监督结论：第十轮最终复验确认 R10-07/R10-08/R10-09/R10-16 可关闭，R9-03/04/05 与 R10-01/04/05/06/10/12/14/15 保持关闭；本轮开放项为 **R10-02、R10-03、R10-11、R10-13、R10-17、R10-18**，统一标“整改中/待监督独立复验”，不自行关闭。
- 修复：`glb_inspect.py` 以 glTF joint node 身份逐 skin 校验（含重复节点/不同 node 同名/额外节点）、`infer/validate/recover` 共用；`bone_edit.py` 为 0/1 类别及侧别迁移记录完整签名并阻断新增类别；coordinate-only 旧报告改为 `estimated=true/provenance=bind_report_unverified/tail_source=bind_report_unverified` 候选而非 exact，并升 `REST_RULE_VERSION=was-rest-skeleton-v5`；`pipeline.py`/`api.py`/`compose_mount.py`/`mounts.py`/`MountsView.vue` 明确多骨架组合为终态并阻止 `rig/bone_edit/equip/actions/action/weight_edit/mesh_repair` 派生；README/状态文档同步。
- 红→绿：修复前 8 个定向回归 **8 FAIL**（`/tmp/was_r10_final_red_tests.log`）；修复后 7 个后端专项 **Ran 7 tests in 27.286s — OK**（`/tmp/was_r10_final_green_targeted_clean.log`），R10 合同+便携 **40/40 OK（95.846s）**（`/tmp/was_r10_final_contracts.log`）。
- 最终实测：`scripts/run_tests.sh` → **Ran 231 tests in 708.045s — OK（0 skipped）**，Vite **103 modules / 3.49s**；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）；真实 Chrome `ROUND10_SKELETON_EDITING_UI_OK`、`ROUND10_POSE_PREVIEW_UI_OK`、`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND10_THICK_SNAP_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`（18 屏/0 error，含终态边界提示）；用户两 GLB SHA 未变。
- 内部包：`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`；dist/安装副本 strict codesign、双 `package_verify --smoke`、源码→Release→安装 **35/35**（self-test 4/4）；安装版 App PID **87558** / backend PID **87579** / `127.0.0.1:53707`，`/api/health` ok=true。旧进程已退出，未 commit/push，未改 `.supervision/`；边界见 README 与 PACKAGING。

### 第十轮独立复验（Re-audit）后续整改（历史，上一轮；以顶部 Final Audit 为准）

- 监督独立结论：R10-01/04/05/06/10/12/14/15 与 R9-03/04/05 已关闭；R10-02 主路径通过；仍开放 R10-03（第二套 skin 覆盖）、R10-16（mesh_repair 按 kind 误拒）、R10-07（编辑会话/确认状态）、R10-08（旋转镜像轴）、R10-09（root-bone scale legacy 拓扑）、R10-11（local 全量 clone/串权净增）、R10-13（低层契约/恢复字段）。
- 本轮已完成上述七项整改：全局逐 skin 覆盖校验 + `validate_rest_record_against_glb` 逐 skin 候选校验；`mesh_repair` 改按源 GLB `has_skin` 门禁；RiggingView 会话/草稿/子树/历史清理及 dirty confirm 阻断；armature-local topology frame 驱动旋转镜像与 root-scale legacy 拓扑；`local_vertex_envelope` 真局部计算与逐顶点跨肢签名 guard（含 20k 顶点性能/失败注入）；connection 类型专属字段、inferred provenance、actual-map 完整集、transform_axes 与恢复顶层矛盾字段 fail-closed。`compose_mount.py` 移除多骨架组合中的 partial rest extras，避免组合 GLB 产生未覆盖 skin。
- 最终实测：`scripts/run_tests.sh` → **Ran 231 tests in 661.590s — OK（0 skipped）**；前端 103 modules / Vite build 1.08s；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`、`test_p5_mounts` 11/11、`test_round5_mounts` 8/8；真实 Chrome `ROUND10_SKELETON_EDITING_UI_OK`、`ROUND10_POSE_PREVIEW_UI_OK`（root scale .5/2 + z90/-z90/nested 镜像）、`ROUND10_THICK_SNAP_UI_OK`、`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`。用户 textured/white GLB SHA 前后不变。
- 内部包重建：dist/安装副本 `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`、`WAS_RELOCATED_SMOKE_OK`、strict codesign/双 smoke/35/35 源码同步通过；新安装版 App PID 45483 / backend PID 45507 / `127.0.0.1:60660` `/api/health` ok=true；旧进程已退出。**R10-03/07/08/09/11/13/16 仍为整改中/待监督独立复验；未 commit/push；未改 `.supervision/`。**

### 第十轮独立复验整改落地（R10-01～R10-15，2026-12-29，整改中 / 待监督独立复验）

- **范围/状态**：按 `.supervision/ROUND10_REPORT.md`/`ROUND10_ISSUES.md`/`HANDOFF_ROUND10.md` 逐项整改 R10-01（S0）～R10-15（S3）；不把本轮标为完成/关闭。保留既有 P1–P6、R8、R9 回归，不降低阈值、不跳过/xfail；未修改 `.supervision/`、未 commit/push。
- **关键修复**：`pipeline.py` 派生前置门禁与确认状态继承（R10-01/05）、`rest_contract.py` v3 语义签名/校验（R10-02/13）、`glb_inspect.py` 多组 skin 显式拒绝 + exact rest coverage + spec-correct IBM/row4/bufferview 校验（R10-03）、`bone_edit.py` 父变换 detach/0.1mm 容差/真正 local/锁区/跨肢串权硬阻断（R10-04/10/11）、`twoBoneIk.ts` 不等长与有限性修正（R10-06）、前端状态复位/固定镜像轴/local 拓扑（R10-07/08/09）、X-ray 遮挡/姿态笔刷状态（R10-14）、路径硬断言/无 skip 运行器/真实 overlap 深度锁（R10-15）；`apply_actions.py` + pipeline 将 `WAS_Bake_*` helper root 加入 v2 rest record 并限制 delta（解决 P2/P6 挂点动作保留链）。
- **最终实测**：`apps/warfire_asset_studio/scripts/run_tests.sh` **Ran 228 tests in 600.813s — OK（0 skipped）**；`vue-tsc --noEmit` + Vite build 103 modules built 1.05s。新增合同测试 `test_round10_supervision_contract` 6/6、`test_round10_topology_contract` 8/8、`test_round10_rest_contract` 19/19（含跨肢 guard）；真实 Blender 5.3.1/Godot 4.8 `round10_rest_roundtrip_probe.py`、`test_p5_mounts` 11/11、`test_p2_batch`/`test_p3_render`/`test_p6_remediation`/`test_round2_core` 均绿；真实 Chrome 7 组 UI 通过（详见 TEST_RESULTS）。用户 GLB SHA 未变。
- **内部包**：`Release` `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90625921`、Tauri 85.45 MiB/92M 磁盘、`WAS_RELOCATED_SMOKE_OK`；dist 与 `~/Applications/Warfire Asset Studio.app` 严格签名/两份 `package_verify --smoke` 通过；源码→Release→安装后端 **35/35**；新安装副本 App PID 69458 / backend PID 69482 / `127.0.0.1:62478` `/api/health` ok=true。旧安装残留进程已清理后再构建启动。
- **未验证边界**：Blender 4.3.2 未实机、未做收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审核；方案 A 仍显式拒绝多组 `JOINTS_n/WEIGHTS_n`；内部 ad-hoc 包非 Developer ID/公证分发。**等待监督方独立复验后关闭。**

## 第十轮监督整改（提示词 1、2，2026-12-29，整改中 / 待复验）

> 监督来源：用户转发的第十轮监督指令，明确本轮只做提示词 1（骨架数据一致性）与提示词 2（拓扑联动/显示/权重与姿态验证），不实施提示词 3、4、52 根精细人形模板或新的拟合阈值。未修改 `.supervision/`，未 commit/push，未调用收费 API、未上传资产、未安装 TRELLIS.2。

- **唯一静止骨架真值与版本化元数据**：新增 `backend/warfire_asset_studio/rest_contract.py`（`was-rest-skeleton-v2`，joint 唯一坐标表、显式 shared/offset/root 连接、局部轴、签名/topology hash、坐标空间 `armature_local_gltf`、0.1 mm 拓扑容差）。`bind_template.py` 初绑即生成同一 v2 record，写入 GLB `nodes[].extras.was_bone_rest`（`export_extras=True`）与 manifest/report；`glb_inspect.py` 以真实 GLB 节点 world TRS、父子层级、skin 与 inverseBindMatrices 校验，支持旋转/缩放父节点、多 mesh/多 skin，损坏/冲突元数据 fail-closed。`pipeline.py` 将 `TOOLCHAIN_SIGNATURE` 升至 `was-p2-blender53-godot48-r8`、加入 `was-rest-skeleton-v2` 缓存键，并在 rig/equip/actions/action/weight_edit/bone_edit/repair 派生链继承并交叉校验同一 record；旧 r7/r9 缓存不命中。新增 `extract_rest_record.py` 与 `recover_rest_record_from_bind_report()`：缺失 v2 时先查 manifest/report/`editable.blend`，仅当恢复值与真实 GLB 节点/IBM 一致才采纳；否则显式 `estimated=true` 生成候选，人工确认（`rest_confirmation_status=pending→confirmed`）前不更新 latest/published。
- **拓扑联动与编辑语义**：后端 `rest_contract.py` 与前端 `boneTopology.ts` 共享确定性操作语义（move_joint / move_bone_segment / move_bone_subtree / set_bone_tail / mirror_subtree），关节共享 ID 原子联动，`hips→thigh` 保持显式 offset 与髋宽，分叉点（骨盆尾/脊柱头/颈根/双锁骨）同步；前端删除旧的 3 mm 邻接启发式，前端/后端拓扑向量由 `round10_pose_preview_ui.py` 对真实绑定记录逐点比对。修复 `mirrorBoneSubtree` 误用 source joint ID 导致镜像不更新对侧的缺陷；`GlbViewer.vue` 用共享拓扑应用拖拽，支持撤销/重做/重置/Esc 取消、数值输入、镜像、移动子树、空白拖动旋转视角与滚轮缩放；右侧参数字段保持 `BoneNumberField` 单步与滚轮不改值。`RiggingView.vue`、`threeBoneOverlay.ts` 显示实体八面体骨段/球形关节/屏幕像素双限幅、共享点只画一次、offset 细辅助线、局部隔离与正/侧/背/手部聚焦；拾取代理 18–24 px，透明代理命中/28 px 不误选均实测。
- **吸附与重叠/厚衣**：`GlbViewer.modelSnapPoint()` 强制双面射线配对，取每对象前后表面中点，优先最近锚点深度；多候选歧义时锁定已有深度，不保留初始表面偏移、不跳到对侧重叠肢体。真实 Chrome 使用用户 `textured_mesh.glb` 隔离副本（4.1 MB，原件 SHA `31ba6714…efe8`）：侧视 3 个候选、厚度 `0.208941 m`、锚点深度差 `0.045317 m`、拖动后单步撤销恢复，原件/副本 SHA 不变；正/侧/背截图与近/远滚轮截图见 `build/warfire_asset_studio_ui/round10_snap/`。
- **权重保护**：`bone_edit.py` 默认 `weight_policy=preserve` 只读校验并保持既有权重（`recalculated=false, changed_vertices=0, before_digest=after_digest`）；`local`/`full` 必须显式提交，支持最多 64 个世界空间锁区、受影响两环邻域、局部/全量重算后恢复锁区并报告前后差异，强制 0 未绑定/Top4/归一化 ≤1e-5；管线本地化失败/取消不入新版本，不改候选状态与 latest。真实保留/局部/全量及失败隔离见下条测试。
- **姿态预览（不写回 rest）**：新增 `frontend/src/twoBoneIk.ts` 纯算法（min/max 屈曲限位、极向量防反折、过远/过近夹紧、骨长误差），`GlbViewer.vue` 在运行时 bone pose 上实现 FK 单骨旋转与手脚双骨 IK；`RiggingView.vue` 将姿态面板置顶并显示可达/夹紧原因、弯角、骨长/末端误差；支持数值与画布末端指针拖拽，切换骨骼/关闭/重置即恢复，写回标记始终 false；不创建版本。
- **真实验证（开发自测，状态仍待监督复验）**：
  - `tests.test_round10_rest_contract` **11/11 OK（41.009 s）**（含初绑 v2 GLB/manifest、两轮 preserve、局部/全量锁区与失败候选保持、缩放父节点/多 skin/IBM、损坏元数据拒绝、report/`editable.blend` 恢复、估算 rest 人工确认候选、全量缓存/r7 不命中）；`test_round10_topology_contract` **8/8 OK（0.007 s）**。
  - `tests.test_p1_e2e` **9/9 OK（37.219 s）**；`test_round9_bone_edit` + `test_round9_anatomical_fit` **11/11 OK（52.321 s）**；`test_round8_actions_preserve` **5/5 OK（49.539 s）**；`test_round6_skin_sets` **8/8 OK（1.502 s）**。
  - 完整后端 `apps/warfire_asset_studio/scripts/run_tests.sh`：**`Ran 214 tests in 532.028s — OK`**（旧 195 项全部保留 + 本轮 19 项，无 FAIL/ERROR/skipped；日志 `/tmp/was_r10_full.log`）；前端 `vue-tsc --noEmit` 与 Vite build **103 modules，built in 1.05s**。
  - `round10_skeleton_editing_ui.py`：`ROUND10_SKELETON_EDITING_UI_OK`（颈根共享锁骨同步、骨盆骨段双端同步、双髋 offset 宽度保持、移动子树、镜像+两次单步撤销、Esc 取消、8 px 命中/28 px 不命中、正/侧/背/手焦点、实体球直径 11 px/pick 20 px）。
  - `round10_pose_preview_ui.py`：`ROUND10_POSE_PREVIEW_UI_OK`（共享向量 neck/hips/thigh.L/mirror 逐点对比；FK 拖动投影变化；IK 可达弯角 77.643°、骨长误差 3e-8 m、目标误差 4e-8 m；过远 5.0° 夹紧、过近 150.0° 夹紧；指针拖末端更新目标；预览后版本数不变；局部隔离 2 骨；480×800 姿态面板 480/480 无横向溢出）。
  - `round10_thick_snap_ui.py`：`ROUND10_THICK_SNAP_UI_OK`；`round10_legacy_confirm_ui.py`：`ROUND10_LEGACY_CONFIRM_UI_OK`（v0002 candidate/estimated，latest 仍 v0001；点人工确认后 v0002 published，原 GLB SHA 不变）。
  - `round10_rest_roundtrip_probe.py`：`ROUND10_REST_ROUNDTRIP_OK`；bent_elbow 初绑→右肘 +10 mm→+12 mm→追加 `idle` 且回读 Godot 全片段，**未动端点最大漂移 0.0 m、共享点最大间隙 0.0 m**；CSV `docs/warfire_asset_studio/evidence/round10/rest_endpoint_roundtrip.csv`、summary `rest_roundtrip_summary.json`。
  - 既有 UI：`round9_bone_editor_ui.py` `ROUND9_BONE_EDITOR_UI_OK`；`round9_settings_ui.py` `ROUND9_SETTINGS_UI_OK`；`ui_smoke.py` `UI_SMOKE_OK`（18 图/0 error）。本轮未重新执行 R9-01 之外的提示词 3/4，也不宣称 52 根精细模板或手指验证完成；手指/指缝在 `standard_humanoid_18` 中无对应骨骼，留待后续精细模板，不伪造结果。
- **已知边界**：仍未用真实复杂正式美术完成人工验收；未做新拟合精度阈值、52 根模板、手指自动绑定、Blender 4.3.2 兼容；真实用户的原始文件未修改；Release 包同步结果见 `docs/warfire_asset_studio/PACKAGING.md` 与 `docs/STATUS.md` 本轮记录。**R10 全部条目与 R9-03/R9-04/R9-05 均保持“整改中/待复验”，等待监督方独立复验后关闭。**

## R9-02 用户反馈追加：中文骨骼标签与缩放跟随（2026-12-27，整改中 / 待复验）

- `threeBoneOverlay.ts` 改用既有 `boneLabel()` 中文映射，标签字体 27→36px、动态 Canvas 宽度与最高 2× DPR，并启用 `sizeAttenuation: true` 让 Sprite 随透视相机缩放；标签世界高度按模型半径自适应。
- `GlbViewer.vue` 增加选中骨标签的真实屏幕宽高诊断供回归使用，用户界面行为不变；保留标签显示/隐藏、选中/悬停显示、X-ray 与动画页骨骼叠加。
- 真实 Chrome `round9_bone_editor_ui.py` 通过：`右前臂` 标签默认 64.57×30.71px，滚轮放大后 84.33×40.11px，拉回恢复；既有骨骼拖动/撤销/自定义步进/视角旋转、1440/480/浅色、0 browser error 全保留。
- 前端 typecheck 与 Vite build（101 modules）通过；从当前源码重建 Release 并同步默认 `dist` 与可选 `~/Applications`，严格签名和 relocated smoke 通过。R9-02 仍为**整改中/待复验**；已按用户指令本地提交（未 push）、未改 `.supervision/`。

## R9-02 用户反馈追加：选中骨标签外置箭头与底部提示布局（2026-12-27，整改中 / 待复验）

- `threeBoneOverlay.ts` 增加选中骨 callout：基于当前相机和模型屏幕半径将标签放到模型外围，并在骨骼中点与标签边缘之间绘制 `ArrowHelper` 箭头；`GlbViewer.vue` 每帧在骨骼更新后重算，支持旋转、缩放与视口安全区限制。
- `RiggingView.vue` 将 `viewer-toolbar` 与 `weight-legend` 改为 `.rig-bottom-stack` 纵向排列，说明文字固定位于按钮下方，1440 与 480 宽度均不再遮挡按钮。
- 真实 Chrome `round9_bone_editor_ui.py` 通过：callout 横向距离 255.23px、箭头长 86.32px、滚动放大后仍可见且不越界；底部布局三组检查均 `below=true / overlap=false / buttonOverlap=0`；原有编辑/撤销/步进/旋转与 0 browser error 全部保留。前端 typecheck/build 与 Release/安装同步通过；状态仍为**整改中/待复验**。

## 第九轮监督整改（R9-01～R9-05，整改中 / 待复验）

- **范围与状态**：处理 `.supervision/ROUND9_REPORT.md` / `ROUND9_ISSUES.md` 中用户实测与产品要求 R9-01～R9-05；不回退第八轮修复。全部 R9 项保持**整改中/待监督独立复验**，不自行写“完成/关闭”；已按用户指令本地提交（未 push）、未修改 `.supervision/`、未调用收费 API/上传资产/安装 TRELLIS.2，用户原始 GLB 只读，所有实测只用临时 workspace/GLB 副本。
- **R9-01 自动解剖拟合与门禁**：新增 `blender_scripts/rig_fit.py`，`bind_template.py` 不再用包围盒+统一方向/固定模板长度绘制手臂。当前实现从网格横向截面轨道拟合肩、腕、指尖和髋、膝、踝、脚尖；按肩→指尖弦的正交截面半径最小值识别腕部，肘部以两段中心线回归增益/曲率证据判断真实弯曲，直臂才用实测肩腕跨度的人体比例先验；上臂、前臂、手、大小腿、脚各段独立取端点与长度。新增 `anatomical_fit` 报告与统一门禁：终端越界、关节中心线偏差、每骨段网格内比例、左右长度/镜像对称、置信度；失败返回 `needs_manual_rig_review`，不得发布。`pipeline.py` 将规则版本纳入 rig 缓存键并在 manifest/result 写入贴合度摘要；不改变 18 骨/0 未绑定/Top4/R8 逐片段门禁。`pipeline.py` 在自动权重失败时对体素代理 100/80/64/50/40 多尺度重试，仍强制 0 未绑定、Top4、归一化。实测 `textured_mesh.glb` 的肩/肘/腕由旧直线比例改为左右近似对称的实测关节，肘向近端回到真实肘区、腕收回到真实腕区、手末端在网格内；`mannequin_static`、`white_mesh` 与 3 个不同身高/比例/姿态的临时人形全部通过真实绑定和形变；单椭球低置信度输入在 Blender 报告 `needs_manual_rig_review`，API rig job failed 且仍只有 v0001、无 v0002/current pointer；真实 API textured rig 发布 v0002 并写 manifest `rig.anatomical_fit`，同参重跑命中新缓存不重复建版本。回归：`backend.tests.test_round9_anatomical_fit` 7 项。
- **R9-02 手动骨骼编辑与实体骨骼显示**：新增 `blender_scripts/bone_edit.py`、`bone_edit` job/API、候选人工确认路由；前端以 `threeBoneOverlay.ts` 八面体骨段+球形关节替换细线 `SkeletonHelper`，分色/X-ray/半透明/高亮/名称标签；`RiggingView` 提供射线拾取编辑、父子连接同步、镜像、撤销/重做/重置、候选保存与人工确认；`AnimationView` 增加显式骨骼叠加开关。编辑位置会真实重算/迁移权重并强制 0 未绑定/Top4/归一化误差≤1e-5，再跑全片段形变/时长/Godot 4.8；只产生 `state=candidate`，不覆盖原 GLB/历史版本/current pointer；GLB armature extras `was_bone_rest` 保存末骨全长供刷新回看。定向测试 `test_round9_bone_edit` 4 项（含用户 textured 临时副本 rig→bone_edit，原 SHA 不变）、旧后端 180 项与真实浏览器骨骼编辑 UI 均通过。按用户反馈完成两轮易用性优化：① 骨段半径因子 `0.028→0.022`、关节 `0.039→0.031`；② 撤销 X/Y/Z 轴选择，拖关节/骨段两端在相机屏幕平面自由移动，空白处左键拖动旋转视角、滚轮缩放；新增默认开启的“贴合模型”（按鼠标射线模型前后表面中点吸附进肢体内部，可关闭后自由调深度）；选中骨显示两端手柄（末端骨增加尾柄）；右侧坐标/长度拖动时实时刷新；新增 `BoneNumberField.vue` 自定义 ▲/▼ 单步按钮替代原生 number spinner，滚轮只滚动面板，实测单次点击只变一步、0.9 秒内不继续跑值。真实 CDP 拖关节/空白转视角/单步采样/撤销恢复、typecheck/Vite build（101 modules）、`ROUND9_BONE_EDITOR_UI_OK`、Release 重建/签名与 dist/可选安装更新均通过。
- **R9-03 / R9-04 设置页诊断与裁切**：`SettingsView.vue` 以统一 `reason_code` 映射工具环境页与模型服务页：`home_missing→未安装/未配置`、`manifest_missing→缺少工具清单`、`manifest_invalid→清单无效`、入口异常、仅真正 `weights_missing→缺少模型权重文件`、`license_missing→缺少许可信息`、`policy_blocked→本机禁用`；tooltip 明确权重是可选 UniRig checkpoint，不是动作库或 GLB 蒙皮权重。`.settings-body > * { flex: 0 0 auto }`、稳定滚动条槽、明确滚动条/footer 不遮末行，可选工具标题显示真实“共 3 项”，窄屏单列。真实后端 home_missing 与 9 个 reason fixture、1440×849/1024×768/820/480、浅色主题、键盘/滚轮滚动与 3 个配置按钮回归 `ROUND9_SETTINGS_UI_OK`（`tests/round9_settings_ui.py`），截图在 `build/warfire_asset_studio_ui/round9_settings/`。
- **R9-05 免安装 `.app` 交付**：`build_app.sh release` 在源包 `package_verify --smoke`+严格验签后，再复制到 `apps/warfire_asset_studio/dist/` 同盘 staging，二次验包/验签后原子发布固定 `dist/Warfire Asset Studio.app`，不新增 zip/dmg；`dist/` 被 `.gitignore` 忽略。README/PACKAGING 将“直接双击默认 `.app`”置顶，`install_app.sh` 仅作可选安装/升级/回滚，明确数据目录 `~/Library/Application Support/Warfire Asset Studio/workspace`、App 本体只读、quarantine/Gatekeeper 与开发者 ID/公证边界。最终已从 R9 工作树重建：`files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、Tauri 85.27 MiB、dist 92M；dist 与可选安装副本严格 `codesign`/`package_verify --smoke` 通过，源码→Release→已安装后端 **33/33** 同步；复制到临时 Downloads 后 `open -na` 实际启动，主/后端进程均来自临时 `.app`，后端监听 `127.0.0.1:52495`，`/api/health={"ok":true,"version":"1.0.0-p1","paid_cloud_enabled":false}`，清理后 `found=0/residual=0`。证据见 `TEST_RESULTS.md` 与 `PACKAGING.md`。
- **R9 定向实测**：`test_round9_anatomical_fit` 7/7、`test_round9_bone_edit` 4/4、`test_round9_portable_app_delivery` 4/4；真实浏览器 `round9_settings_ui.py`、`round9_bone_editor_ui.py` 均 OK（1440×900/480×800、浅色、0 浏览器 error）；旧 180 项回归 `Ran 180 tests in 734.615s OK`；包含新增 15 项的完整 discover **`Ran 195 tests in 656.502s — OK`**（无 FAIL/ERROR/skipped），含真实 Blender 5.3.1/Godot 4.8 渲染/骑乘/双车/轮轴/姿态与用户两份 GLB。
- **未验证项/残余风险**：自动拟合/权重迁移对极端拓扑、强遮挡服装、强烈非对称姿态仍可能失败并转人工；3 个参数化人形不替代正式复杂美术 GLB。glTF 2.0 不存 Blender 编辑骨尾长度，标准多骨重导入会按父骨长度推断叶骨末端；本实现保持 18 骨、在源 `.blend`/`bind_report`/`was_bone_rest` 中保存并门禁真实手脚末端（textured `max_terminal_outside_m=0.001487m`、`min_segment_inside_ratio=0.9512`），未增加额外非变形 tip helper；若监督以重导入推断尾端作为唯一外部口径，需要确认是否允许 helper 骨。真实 Blender 4.3.2 未实机；未做收费 API/长时大批量压测；对外 Developer ID/公证暂缓。

## 第八轮监督整改（历史记录；第九轮监督复验已确认 R8-01/R8-02/R8-05/R8-06 关闭）

- **范围与状态（历史）**：R8 当轮处理 `.supervision/ROUND8_REPORT.md` / `ROUND8_ISSUES.md` 的 R8-01、R8-02、R8-05、R8-06；R8-03/R8-04 仅保留第三方 Linux 4.3.2 审计记录，不开发兼容。第九轮监督复验已确认 **R8-01/R8-02/R8-05/R8-06 独立复验通过并关闭**；以下为当轮整改历史。
- **R8-01/R8-02 实现**：`godot_verify.py` 改为对 Godot 实际加载的全部片段逐段真实采样，声明清单与加载集合缺失/额外/重名/改名歧义阻断，`expected_action` 仅作专项断言；删除 `deformation_exempt` 名称豁免，按实际证据分类 `skinned_deformation`/`pure_root_motion`/`rigid_articulated_motion`/`zero_motion`，`rule_version=godot-animation-coverage-v2`；`pipeline.py` 在 rig/equip/actions/weight_edit/mesh_repair 全路径传完整最终动作清单与时长基线，失败不入版本/指针/成功缓存，`TOOLCHAIN_SIGNATURE` r6→r7，manifest/cache 复用需规则版本与全覆盖证据。
- **R8-05 实现**：`apply_actions.py` 保留导入动作的 QUATERNION 曲线/骨骼模式并显式重采样到统一导出 fps（12fps，保持秒时长），新建动作写 QUATERNION F-curve，导出前逐动作校验时长/运动/无 Euler 曲线；`apply_equipment.py` 保留/恢复导入旋转模式。真实 Blender 5.3.1：原始 `mannequin_rig` + idle 后 `elbow_test` 仍 1.0s/真实形变（0.286036m），idle 1.0s/0.035610m；两个好片段 + idle 三段全通过；坏保留片段 batch 失败且无新版本/pointer/cache；旧 r6 坏 v0003 不命中并生成正确 v0004。
- **R8-06 实现**：`environment.py` 引入显式 `BLENDER_VERIFIED_MATRIX=((5,3,1,"Darwin","arm64"),)`、`blender_version_supported()`、`require_verified_blender_runtime()`；真实 5.3.1 仍 ready/offline_ready，4.3.2/4.4/5.2/5.3.0/5.3.2/5.4 等未登记版本 blocked/unverified 且不跑能力探针/不启动 Blender 任务；`pipeline.execute_job` 对 Blender 依赖任务启动前 fail-fast；`docs/ENVIRONMENT.md` 登记矩阵与未来升级流程。
- **实测（修复前→修复后）**：R8-01/02 新回归修复前 `Ran 10 tests in 91.688s FAILED (failures=21)`，R8-05 修复前 `Ran 3 tests in 24.764s FAILED (failures=3)`、旧 r6 缓存回归在 r8 快照 `FAILED (failures=3)`，R8-06 修复前 `FAILED (failures=2, errors=1)`；修复后 R8 全部新测试 `Ran 21 tests in 173.117s OK`。复制监督探针到 `/tmp` 复跑：`r8_independent_probe.py` 所有坏输入 failed/无 pointer、two_good 两段均检查、true pure root 与 legal rigid wheel passed；`r8_mannequin_single_preserve_batch_probe.py` elbow_test 1.0s/0.286m + idle 1.0s/0.0356m 全检查；`r8_mannequin_two_good_batch_probe.py` 三段全过；`r8_mannequin_batch_probe.py`/`r8_mannequin_independent_probe.py` 坏保留片段 rig failed；原 `check8.py` 五类反例全部 failed；`r8_environment_policy_probe.py` 仅真实 5.3.1 ready、其他模拟版本全部 blocked。
- **历史资产清单**：`history_inventory.py` 只读扫描真实旧 workspace，输出 `/tmp/was_r8_history_inventory.json`：1 资产 `textured_mesh`、3 版本、2 个派生版本 v0002/v0003 均需人工复检（`legacy_or_missing_animation_rule_version`、`animation_coverage_incomplete`）；DB SHA 前后不变、未产生 WAL/SHM；清单见 `docs/warfire_asset_studio/ROUND8_HISTORY_RECHECK.md`。不自动删除/覆盖/宣称修复历史版本。
- **完整后端回归**：`Ran 180 tests in 490.653s — OK`（旧 159 项全部保留 + R8 新增 21 项；无 FAIL/ERROR/skipped；`/tmp/was_r8_backend_full.log`）；用户 `textured_mesh.glb`/`white_mesh.glb` 临时副本真实 rig 均 passed v0002，输出 SHA 与第七轮一致（`/tmp/was_r8_dev_user_outputs.log`）。
- **内部包内部自测构建（不替代监督复验）**：当前工作树 `build_app.sh release` → `WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.16 MiB/92M、严格签名；安装副本 `package_verify --smoke` 通过；源码/Release/安装包后端 31/31 一致；新包 App PID 58960/内置后端 58966（`127.0.0.1:52784`）`/api/health` ok=true。
- **保留边界**：未实跑真实 Blender 4.3.2；未调用收费 API/长时大批量压测；旧动作显式重采样至 12fps 后形变统计与原 24fps 采样有约 0.253→0.286m 差异（非零且通过既定阈值）；未改前端。等待监督方独立复验。

## 第六轮监督整改：R6-01（R5-01 残余，S1，已独立复验通过 / 关闭）

- **当前状态**：监督方第七轮独立复验（`.supervision/ROUND7_REPORT.md`、`HANDOFF_ROUND7.md`）确认 **R6-01 独立复验通过并关闭，R5-01 一并关闭**；本轮未发现新的未关闭缺陷。原两个畸形变体与额外边界变体（全零额外组、仅第 2 组、脱离 skin）均检查失败、导入 400、assets/versions/jobs/pointer 均 0；159 项后端回归、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB、13/13 真实浏览器 UI、前端构建与源码同步全部通过。未修改 `.supervision/`，未调用收费 API/上传资产/安装 TRELLIS.2，原始 GLB 只读。
- **方案与实现**：采用监督建议的方案 A，显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）额外影响集，不静默忽略。`glb_inspect.py` 新增多组解析与完整诊断（成对/类型/数量/有限值/0..1/跨组归一化/重复非零关节/绑定 skin 局部索引），额外组存在即 `multiple_skin_influence_sets_unsupported`，`has_skin=false`、`rig_ok=false`、`skinned_primitive_count=0`，`rig.rule_version=skin-binding-v3`，并报告 `influence_set_count/unsupported_influence_set_count/duplicate_joint_references`。`pipeline.py` 将 `TOOLCHAIN_SIGNATURE` 提升为 `was-p2-blender53-godot48-r6`，让旧 r5 派生缓存定向失效；源检查、产物检查、复用/缓存入口共用 `inspect_glb` 规则。
- **回归与实测**：新增 `backend/tests/test_round6_skin_sets.py` 8 项回归；修复前 `Ran 5 tests ... FAILED (failures=12)`，修复后 `Ran 8 tests in 1.483s ... OK`。复制监督探针到 `/tmp` 复跑（不改 `.supervision/`）：`duplicate_weight_sum_2` 与 `invalid_joint_index_in_set_1` 均 `inspect.ok=false`、`has_skin=false`、导入 HTTP 400、`unexpected_acceptance=false`；后者 `invalid_joint_references=4089` 且报 `JOINTS_1[0]=255`。
- **完整回归与兼容**：完整后端 **159/159 OK（300.746s）**（原 151 项全部保留 + R6 8 项；含真实 Blender 5.3.1/Godot 4.8 正例与旧 `blender_rig/mannequin_rig/static`、用户 `textured_mesh.glb/white_mesh.glb` 流程）；阈值未降低；`round5_export_ui_regression.py` 真实 Chrome UI **13/13 PASS**（`ROUND5_EXPORT_UI_OK`）。
- **本地提交与提交后重建**：提交 `29f25cb57b415f098af7a38701678ff675f88b58`（49 文件：40 修改 + 9 新增；不含 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物及负责人交接包改动；未 push）。提交后 `build_app.sh release` → 前端 `vue-tsc --noEmit && vite build` built in 1.01s、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid；`install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；`package_source_sync.py` → 工作树/Release/安装包后端 **30/30** 一致；安装副本 `package_verify --smoke` 通过。
- **新包启动**：启动前确认无旧 WAS 后端/预览端口占用；新包进程来自 `~/Applications/Warfire Asset Studio.app`（PID 69033），内置后端 PID 69047 监听 `127.0.0.1:59885`，`/api/health` 返回 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`；旧仓库 Release 进程无残留。
- **未验证/残余**：未实跑真实 Blender 4.3.2 跨版本、正式复杂 GLB/人工美术审核、付费 Provider；方案 A 拒绝数值合法的多组蒙皮（如需完整支持另立方案 B）；未追溯清理旧工作区历史坏版本。
- **复验与关闭状态**：**独立复验通过 / 关闭**（R6-01 与 R5-01 均已关闭，依据监督方第七轮独立复验报告；开发方不再等待关闭）。

## 第五轮监督整改（2026-12-26 开发自测历史；R5-01 残余转入第六轮）

> 状态口径：以下为第五轮当轮开发方自测历史记录。监督方第六轮独立复验（`.supervision/ROUND6_ISSUES.md`）确认 R5-02～R5-08、R5-10、R5-11 及 R4-01～R4-05 通过；R5-01 后由第七轮独立复验（`.supervision/ROUND7_REPORT.md`）随残余 R6-01 一并关闭；R5-09 本机路径通过、真实 4.3.2 跨版本实机未验证；R4-06 对外分发/公证/正式许可合规按任务范围暂缓。

- **最终开发自测快照（仅待监督复验）**：当前工作树完整后端 **151/151 OK（377.013s）**；前端 typecheck/Vite build、Rust 8/8、安装器19/19+7/7、SBOM内部安全46 checks、P0完整性/形变、R5渲染17/17、P5真实Blender/Godot、真实贴图人形绑定/发布、导出UI13/13、生命周期UI6/6、a11y、generation回归、真实128px `UI_SMOKE_OK`（18图/0错误）均通过。最终 Release/安装包已重建：`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90274433`，严格签名与搬迁启动通过；源码/Release/安装包后端30/30哈希一致。所有问题仍为 OPEN/待监督独立复验，未 commit/push。
- **P0 蒙皮/形变/UV/白模**：`glb_inspect.py` 改为逐节点→mesh→primitive→绑定 skin 的局部关节校验，JOINTS/WEIGHTS 成对、类型/数量/有限值/0..1/归一化全部检查；`godot_verify.py` 使用真实 Godot CPU 蒙皮采样 17 帧，区分真实形变、纯根运动与命名刚性动作，拒绝 `all_root` 零形变。纹理材质经 `texCoord`/`KHR_texture_transform` 解析所需 UV，支持 glTF 默认/常量材质白模；3 边界/3 退化以警告保留修复入口。TOOLCHAIN/RENDER 算法版本已提升，旧派生/渲染缓存定向失效。
- **R5-04 循环语义**：`resolve_render_action_profile` 为 API/任务/manifest/缓存/Godot 提供同一 effective loop；attack/draw_weapon 非循环含末帧，idle/walk 循环，未知动作必须显式选择，相反覆盖被阻断；前端默认继承并由真实 UI 回归覆盖。
- **R5-05～R5-07 导出**：`effectiveOutputs` 统一 GLB/图集/遮罩，图集关闭时清除遮罩；异步导出绑定本次 render/job/请求快照并校验详情、尺寸、profile、SHA，刷新失败停止且不沿用旧结果；本轮 Godot 交付采用“仅散件”诚实边界，移除虚假完整包/验收配置提示。
- **R5-08 + R4-01/03**：缓存命中在写时复制到本次 render 专属目录并改写 manifest/report 归属，编辑 B 不改 A；MaskEdit 校验 action/version，render 文件读接口校验 hash；时间轴 PUT 在统一锁内 CAS，回滚不覆盖并发成功；目录交换 journal/崩溃恢复；逐帧 beauty/mask hash/bytes/尺寸全量校验；首次渲染写 events SHA，缓存命中校验 events/report 身份、内容、hash 与模板/音效依赖指纹。
- **R5-10 + R5-09**：`bind_template.py` 对分离壳体/贴图 A-pose 人形拟合并回退体素代理权重，再 Data Transfer 回原网格；真实 `textured_mesh.glb` 临时副本实测 24,696 顶点全部绑定、0 未绑定、Top-4、最大和误差 `4.84e-08`、右肘位移 `0.48788m`、Godot 角度差 `65.0°` 并发布 manifest/版本/指针，原 SHA 不变。Action slot 使用 `getattr` 兼容旧版，Blender ≥4.3 与真实能力探针门禁；本机只有 5.3.1，4.3 实际二进制运行未测。
- **R5-11**：用户 `white_mesh.glb` 原文件只读，检查为 warn（3 边界/3 退化）而非 clean，不再因 materials=0 被 400 拒绝，可进入绑定/修复；带纹理正式门禁不回退。
- **R4-02**：安装器在 staging 复制/签名/校验全部成功后才停止旧后端；journal/临时名恢复 `.previous` 轮换与 SIGKILL 窗口，19 项故障注入通过，旧 7/7 保持。
- **R4-04 / P5**：`db.activate_version` 拒绝 aborted/非 pointer_written outbox 并做 expected_latest CAS；无 pointer_written 证据的中断发布不自动激活；P5 逐滚动动作轮轴验证、pose 0.5°精确采样、profile 快照 hash 与失败/恢复单事务收口，真实 Blender/Godot 回归通过；多 skin 组合逐节点校验正例保持通过。
- **R4-05 前端**：loadGroups 可判别失败阻断成功 toast，patch 每 group 序号与失败回滚，Batch/Animation await 后 active/epoch 守卫，Rigging onActivated/onDeactivated 快捷键配对，真浏览器慢响应/失败注入/多标签回归待本轮最终记录。
- **R4-06 内部安全（外部分发暂缓）**：SPDX token 级 NOASSERTION/NONE 阻断、Python/npm/Cargo 元数据证据、主机绝对路径/失效 shebang 清理与 verifier 门禁保持/增强；未做 Developer ID、公证、Gatekeeper、外部分发法律审查，仍仅本机内部使用。

## 当前阶段（核心内部验收已通过；后续按 R4-01～R4-06 做非阻断生产加固）

- **监督状态（第四轮，2026-12-26 16:59 冻结）**：`.supervision/ROUND4_REPORT.md` 确认监督者独立复验判定 **本机内部 V1.0 主流程验收通过、未发现剩余 S0/S1**；R3-01、R3-02、R3-03 已由监督方独立复验关闭。`ROUND4_ISSUES.md` 中 R4-01～R4-06 为非阻断 S2/S3 加固项，当前未宣称已修复。真实付费、正式复杂美术等边界仍未测。开发方未修改 `.supervision/`；本次交付已本地提交、尚未 push。
- **第三轮交付时点记录（历史）**：R3-01～R3-13 的代码整改、隔离副本 100/100 与交付包哈希证据如下；其中三个 S1 后来由第四轮独立复验关闭。
- **R3-01 交付一致性**：最终所有代码修改后重新执行 `build_app.sh release` 与 `install_app.sh`；工作树后端 30 个文件与 Release `.app`、`~/Applications/Warfire Asset Studio.app` **逐文件 SHA-256 全部一致**（`generation.py` 为 `402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`）。
- **R3-02 安装回滚**：`install_app.sh` 的 rollback/trap 仅在已备份时移动/恢复旧 App；`ditto`/staging `codesign`/staging `package_verify` 失败绝不触碰旧 App，替换后 rename/最终 `codesign`/最终 `package_verify` 失败恢复旧版；7 个故障注入用例全过。
- **R3-03 渲染缓存**：缓存命中前校验 record 状态、manifest schema/source/action/profile/quality/godot、atlas/mask/frames/events/sounds/files 路径边界/存在/SHA-256/bytes 与帧完整性；篡改后淘汰旧缓存并重渲染。
- **R3-04 P3 编辑**：时间轴修改后重跑真实 Godot 事件/音频验收；遮罩编辑先 staging 重建/质量校验/Godot，再目录原子替换，失败保留原产物并写 `edit_audit.jsonl`；时间轴/遮罩共用可重入 `render_edit_lock`。
- **R3-05 P5 骑乘**：pose 枚举校验并实际写入动画；vehicle/chariot 在 profile 注册和组合阶段均禁止空 wheels；轮轴验证轴向量/方向/滚动比/左右同步/同动作；组合创建/发布与 job 事务化。
- **R3-06 P6 上传竞态**：Generation 上传/分组以 staging 计数与 `data-upload-busy`/`data-generation-ready`/`data-operation-state` 等可观察完成态更新；p6 测试等待 `footman` 2 refs + 空闲态，隔离副本连续 4/4 通过。
- **R3-07 发布并发**：per-asset 可重入文件锁 + pointer CAS；`_write_json` 唯一临时文件 + 文件/目录 fsync；aborted outbox 禁止重启自动发布；并发交错与两次 reconcile 回归通过。
- **R3-08 Action 缓存**：查缓存前计算并纳入 `manual_ids`、`source_actions` 与 `source_action_metadata`，缓存命中前校验 manifest 的动作保护逻辑。
- **R3-09 外部装备/Manifest/glTF**：外部装备显式新 `glb_path` 不继承旧 hash，旧 `id` 别名保留持久化依赖；派生 manifest 强制 `version`/`asset_id`/`operation`/`inspection.rig`/顶层 `rig.bones`/`files[].bytes` 类型与 `assembly`↔`files` 交叉校验；glTF 扩展索引（textures 扩展、Draco、materials_variants、GPU instancing、lights）全量校验，损坏统一映射为 `manifest_corrupt`。
- **R3-10 模板音效**：`/api/sounds`、timeline sound library、渲染打包统一 `db.sync_template_library`；渲染音效复用 `_build_sound_entries`，缺失/未知/非法音效硬失败。
- **R3-11 Cargo SBOM**：`cargo fetch --locked` 补齐锁定缓存；377/377 Cargo crate 均有有效许可声明（生成 613 个许可文件与 36 个 metadata 记录）；SBOM 共 514 包，Cargo 包无 `NOASSERTION`；`package_verify.py` 对 Cargo NOASSERTION、空 `licenses/rust` 或缺失 crate 许可阻断。
- **R3-12 前端生命周期/竞态**：关闭标签精确 prune KeepAlive 实例与 bitmap/undo/audio/object URL；TeamColor saving 禁 Undo/Redo 且保存不覆盖撤销；Generation providers/groups 初始化与拆并锁定；Tasks/Animation await 后续体 active/epoch 守卫；GlbViewer 空 URL 停 RAF；Compare 键盘切窗；移动抽屉 inert/焦点、48dp、Toast 焦点恢复、TeamColor modal Ctrl+Z 排除、Settings recheck 失败不再报刷新成功。
- **R3-13 子进程环境**：`subprocess_env.py` extra 过滤统一拒绝 `*_KEY`/`*_TOKEN`/`VITE_*`（含 `FAL_KEY`）。
- **S3/文档同步**：进度文档原先写 85 项、监督复验时 discover 为 86 项，本批新增 Round3 回归后当前隔离副本实际为 **100/100**；同步 85.16 MiB/92M 最终包、Cargo 许可、P3/P5/发布/缓存语义与未执行边界，不把监督问题写成已完成。

## 第三轮最终隔离复验（2026-12-26）

隔离副本：`/tmp/was_round3_isolated_20261226_a`（从当前工作树复制 apps/WarfireAssetStudio/tools/docs，排除 `.git/node_modules/target/.venv/build/game/art_assets`；副本内新建 CPython 3.13.16 venv、安装 requirements.lock、在 frontend 目录 `npm ci`）。

| 门禁 | 真实结果 |
|---|---|
| 后端全量 unittest | **100/100 OK（198.737s）**；含 P1 9、P2 7、P3 6、P4 12、P5 11、P6 4、Round2 13、Round3 8 等 |
| 前端 typecheck + build | **PASS**（Vite built in **962ms**；仅既有 GlbViewer 690KB chunk 警告） |
| Rust/Tauri | **8/8 PASS** |
| 监督探针 | **9/9 PASS**（旧 8 个 + `round3_render_cache_bypass_probe.py`） |
| Cargo SBOM 许可 | `package_sbom_licenses.py` **16/16 PASS**：resolved=377/377、missing=0；构建生成 377 crate、613 个许可文件与 36 个 metadata 记录；SBOM 514 包 |
| 安装回滚故障注入 | `package_install_rollback.py` **7/7 PASS**：ditto/staging codesign/staging verify/rename/final codesign/final verify 均保留旧 App；成功安装保留 `.previous`、无 staging |
| UI smoke | **UI_SMOKE_OK**：18 张截图，0 浏览器错误 |
| frontend remediation | **FRONTEND_REMEDIATION_UI_OK**：480px 13 路由；pre-reload 渲染循环 93/93、最终 0、音频 1/1、blob 3 活跃、disposedModels=35、compare_perf_paused_keyboard=true、0 错误 |
| Generation 专项 | **GENERATION_UI_REGRESSION_OK**：5 张截图、providers/groups 初始化门禁、上传无部分组、拆并锁绕过拒绝、0 错误 |
| P6 remediation ×4 | **4/4 PASS**：每次全新临时 workspace/chrome profile，各 6 张截图、0 错误；`footman` 均为 2 refs，`footman 拆分` 最终 0 refs |
| a11y | **A11Y_UI_OK**：浅/深语义对比、焦点/inert、快捷键、Toast 焦点恢复、移动抽屉 48dp、Compare 键盘、Tasks/ARIA 全通过，0 错误 |
| memory probe | **MEMORY_PROBE_OK**：5 标签×20；堆 +313,072 B（max 316,204）；Chrome RSS 1163.72→1168.03 MB、后端 67.14→67.16 MB；切换平均 12.71ms/max 22.06ms；RAF 65/65 最终 0；blob 5/5；0 错误 |
| performance probe | **PASS**：startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 15.363s、compose 3.397s、峰值 RSS 80.6MB |
| 隔离副本 Release | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM packages、377 Cargo crates；bytes=90,271,920；严格 `codesign`、`WAS_RELOCATED_SMOKE_OK`、安装副本验签全部通过 |
| 主工作区 Release/安装 | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM、377 Cargo crates；bytes=90,272,106；严格 codesign、迁移启动、`~/Applications` 安装与安装副本验签均通过，保留 `.previous` |
| R3-01 源码/包哈希 | `tests/package_source_sync.py` 自测 4/4；主工作区与隔离副本均为 **30/30 全匹配**（工作树 ↔ Release `.app` ↔ 安装 App），missing/extra/mismatch 均为空；`generation.py` SHA-256 `402dd04d…d3888e5` |
| 主工作区最终复核 | 当前工作树 `scripts/run_tests.sh` → **100/100 OK（201.097s）** + 前端 build 953ms；同参数监督探针 **9/9 PASS**；源码同步自测 4/4 且主/隔离均 30/30 | 开发方复核记录；监督者第四轮独立复验确认核心通过，R4 S2/S3 另行加固 |
| 进程/端口清理 | `package_cleanup.py --all --verify-none` → found=0/residual=0；目标端口与 PPID=1 Python 无残留 |

## 仍未执行 / 待验收（不得写作已完成）

1. 监督者第四轮已确认核心内部验收通过并关闭 R3-01/02/03；R4-01～R4-06 作为非阻断 S2/S3 生产级加固项留待后续。
2. 真实 Ark/fal 付费单件调用（仅离线契约、模拟传输与闸门；开发/自动测试未发出真实计费请求）。
3. 真实复杂资产（四足/骑乘/战象/战车/机械正式 GLB）与人工美术审核；样例 `formal_gameplay_asset=false`。
4. Tauri 原生桌面窗口人工逐项体验与安装版 GUI 人工验收。
5. 长时间内存浸泡、Retina 2× 全页压力与 GPU 独立显存测量。
