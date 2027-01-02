# 第十一轮收尾批次 4.1 证据：统一绑前确认门禁、真实 provenance 与草稿 revision 并发保护

- 状态：**R11-B4-01 已由监督独立复验通过并关闭；R11-B4-02、R11-B4-03 仍为“整改中 / 待监督独立复验”；批次 4 暂不关闭，暂不进入批次 5。**
- 基线：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`，保留此前全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、真实 headless Chrome。
- 批次 3 及真实测试资产治理缺样阻塞边界保持：9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`。

## 1. 根因与修改

| 残留问题 | 根因 | 修改 |
|---|---|---|
| 无草稿单件 API 与批量路径绕过绑前门禁（R11-B4-02-R1） | `batch._operation_precondition_decided()` 仅在传入 `calibration_draft_id` 时校验；无草稿无骨架模型直接 `auto_bind`。`precheck_row()` 对无骨架 rig 生成 `create/auto_bind`，`pipeline._execute_batch_item()` 固定调用嵌套 rig，不传草稿；低把握模型到 Blender 才失败（新增 2 job），高把握模型直接发布 v0002。 | `rig_calibration.binding_draft_gate()` 成为单件/批量统一服务端门禁：已有蒙皮沿用复用/重绑路径；所有无骨架 rig-create 必须持与资产/版本/实际 GLB SHA/bytes/模板/revision/评估/确认匹配的草稿。无草稿 409 `prebind_calibration_draft_required` 并给出中文原因与 `/model/rigging` `open_prebind_calibration` 恢复入口。`batch.precheck_row()` 对无骨架 rig-create 直接 blocked（批量暂不支持草稿）；`pipeline` 在 cache lookup 前再次校验，`_execute_batch_item()` 对 `has_rig=false` 做纵深拒绝，绝不调用嵌套 rig。 |
| 默认“保存绑定”自动发布并伪造 `user_confirmed=true`（R11-B4-02-R1） | `RiggingView.startBindFlow()` 在无 review 时直接 `performBind()`；`resolve_draft_for_pipeline()` 使用 `user_confirmed OR not requires_confirmation`，把未确认高把握草稿改写成 true；manifest/job result 记录成 `confirmed/user_confirmed=true`。 | 未批准任何高把握自动接受路径：所有未确认草稿 `can_bind=false`、`manual_confirmation_required=true`、`user_confirmed=false`、`auto_accepted=false`；`resolve_draft_for_pipeline()` 原样保留 false 并抛 `prebind_confirmation_required`，绝不伪造。`bind_template.py` 仅在 `can_bind=true` 时正式绑定；内部非发布 `binding_diagnosis` 使用 `diagnostic_mode`，报告保持 `user_confirmed=false/auto_accepted=false`。`RiggingView.startBindFlow()` 对无骨架模型一律打开可审阅校准遮罩，默认“保存绑定”不再自动提交；遮罩显示“待人工确认”与中文提示，必须核对并勾选后点击“确认标记并绑定”；结果显示 `user_confirmed`、`auto_accepted`、`views_reviewed` 与草稿一致。 |
| 默认入口被前置条件误禁用 | 新的 `prebind_calibration_draft_required` 被 UI 当作普通阻断，两个按钮都禁用，无法进入校准。 | RiggingView 识别可恢复绑前码 `prebindEntryAllowed`，保留“保存绑定”/“绑前校准 / 关节标记”与中文恢复入口可点击，点击只打开预览。 |
| 公共 PUT 可省略 revision 或并发覆盖（R11-B4-02-R2） | `RigCalibrationUpdateBody.revision` 可选；`update_draft()` 缺省直接覆盖并递增；DB UPDATE 不带旧 revision 条件。 | API 缺失 revision 返回 409 `rig_calibration_revision_required`；`update_draft()` 强制提供整数 revision；DB `update_rig_calibration_draft(expected_revision=...)` 使用 `UPDATE ... WHERE id=? AND revision=?`，rowcount 非 1 回滚并抛 `StaleRevisionError`；API/核心对缺省、过期、并发失败均不改草稿内容。 |

涉及文件：

- 后端：`backend/warfire_asset_studio/{rig_calibration.py,db.py,api.py,batch.py,pipeline.py}`、`blender_scripts/bind_template.py`。
- 前端：`frontend/src/views/RiggingView.vue`。
- 测试：`backend/tests/test_round11_batch4.py`（由 8 项扩充到 11 项）、新增 `backend/tests/round11_batch4_helpers.py`；按新政策更新的既有测试 `test_p1_e2e.py`、`test_p2_batch.py`、`test_round5_binding.py`、`test_round9_anatomical_fit.py`、`test_round9_bone_edit.py`、`test_round10_rest_contract.py`；UI `tests/round11_batch4_calibration_ui.py`、`tests/ui_smoke.py`。全部既有测试方法保留，无 skip/xfail/删除。
- 文档：`apps/warfire_asset_studio/README.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`、`docs/{STATUS,PROJECT_LOG}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md`。

## 2. 新增与更新回归

- 无草稿单件 API：低把握 `incomplete_blob` 与高把握 `mannequin_static` 均 409 `prebind_calibration_draft_required`，`jobs_delta=0`、`latest=v0001`、无版本/指针/缓存；恢复指向 `/model/rigging` / `open_prebind_calibration`。
- 无草稿批量：`batch.precheck_row()` 返回 `state=blocked / reason_code=prebind_calibration_draft_required`，rig operation `action=blocked` 无 `auto_bind`；batch create 行 blocked，execute 409 `no_ready_rows`，`jobs_delta=0`。
- 高把握自动草稿：创建后 `status=prepared / assessment.status=ready / can_bind=false / manual_confirmation_required=true / user_confirmed=false / views_reviewed=[] / auto_accepted=false`；`resolve_draft_for_pipeline()` 抛 `prebind_confirmation_required`，POST job 409，无版本/指针/缓存；显式 `PUT user_confirmed=true + views_reviewed=[front,side]` 后真实 Blender/Godot 绑定通过，result/manifest 均 `user_confirmed=true / auto_accepted=false / views_reviewed=[front,side]`。
- 真实 Chrome 默认“保存绑定”：点击后打开 `.calibration-overlay`（`status=ready`、`待人工确认`与中文原因），默认草稿 `user_confirmed=0/views_reviewed=[]`，此时无 job、无 v0002；必须核对、勾选确认并点击“确认标记并绑定”后才真实发布 v0002。
- 草稿 revision：缺 revision 返回 409 `rig_calibration_revision_required`，过期 rev 返回 409 `rig_calibration_revision_conflict`，草稿 revision/markers/views 保持原样；两个线程用同一旧 revision 并发 `update_draft` 恰有一个成功、一个 `已被更新` 错误，DB 最终内容只等于胜者；直接调用缺少 revision 也拒绝。
- 既有资源：真已蒙皮复用（mannequin_rig / blender_rig）、手工骨骼编辑、FK/IK、静态旁路、真实渲染/骑乘/动作保留；所有原始用户 GLB 与夹具 SHA 未变。

## 3. 监督原探针复跑（当前工作树）

- `auto_bind_probe.py` → `single_post_status=409`，`latest=v0001`、仅 `v0001/imported`、`draft_count=0`，无 job。
- `batch_auto_probe.py` → batch row `blocked/prebind_calibration_draft_required`、operation `blocked`；execute `409`；`jobs_after=[]`；`latest=v0001`；`drafts=0`。
- `prebind_gate_probe.py` → `single_job_post.status=409`；batch row blocked；`batch_execute.status=409`；`jobs_delta=0`；`latest_version=v0001`。
- `draft_provenance_probe.py` → draft `user_confirmed=false/auto_accepted=false/can_bind=false/views_reviewed=[]`；`job_post_status=409`；`latest=v0001`、versions 仅 `v0001/imported`；不会把自动标记写成 confirmed。
- `revision_probe.py` → `missing_revision_accepted=false`（错误：必须提供 revision）；因该脚本在缺省失败后引用未赋值的 `u`，其 `stale_error` 显示探针自身 `name 'u' is not defined`；正式 stale 与并发行为由 `test_public_draft_put_requires_revision_and_uses_atomic_conditional_update` 覆盖（缺省/过期均 409 且内容不变，原子并发仅一个成功）。日志与 JSON 见本目录 `*_probe.{log,json}`。

## 4. 实测与证据

- 定向新回归：`test_round11_batch4.py` **11/11 OK**，含上述无草稿单件/批量、未确认 provenance、revision 缺失/过期/原子并发，以及原 8 项真实 Blender/Godot/基准回归。日志：`targeted_round11_batch4.log`。
- 完整 `apps/warfire_asset_studio/scripts/run_tests.sh`：`**Ran 289 tests in 923.759s — OK（0 skipped）**；既有 286 项全部保留 + 3 项 R11-B4.1 新回归；`vue-tsc` 通过，Vite **108 modules / 1.47s**；完整日志 `full_tests.log`。`。日志：`full_tests.log`。
- 真实 Chrome 校准 UI：`**ROUND11_BATCH4_CALIBRATION_UI_OK**（默认“保存绑定”打开“待人工确认”预览、初始草稿未确认且无 job/v0002、确认前按钮禁用、确认后真实 v0002）。`；日志 `chrome_calibration_ui.log`，6 张截图在 `screenshots/`（默认“保存绑定”打开预览、待人工确认、最终 v0002、1440×849/480×849/浅色、0 browser error）。
- 真实 Mac `round11_batch2_recovery_probe.py`：`**ROUND11_BATCH2_REAL_PROBE_OK**（Blender 5.3.1 + Godot 4.8；六行/换剑/补盾重试/取消/中断/损坏缓存/换版通过）。`；`real_mac_probe.log/json`。
- 既有 Chrome：`**ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK**（`UI_SMOKE_OK` 18 屏/0 browser error；`ui_smoke` 已按新政策真实勾选确认）。`。
- 基线统计口径说明（R11-B4-01 已关闭，不改算法/试行线）：96 个观测是 **8 个样本行 × 12 个核心关节**，其中 static/rig 与 texture/white 为同源成对样本，**不是 96 个独立人体**；按 `same_source_group` 去重后的 P95 与报告总体值不同（监督报告记录约 2.345%/7.061%，当前报告按 8 行口径为 2.256171%/5.362349%）。JSON/CSV 已列明 `same_source_group` 与配对关系；试行线仍 `provisional_reference_not_a_gate`，`hard_gate_applied=false`，未转为硬门禁。
- 原始只读 SHA（`original_sha256.txt`）：`textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a` 前后一致。

## 5. 未验证与状态边界

- `R11-B4-02`、`R11-B4-03` 仅写“整改中 / 待监督独立复验”；不自行关闭。`R11-B4-01` 已由监督独立复验通过并关闭。
- 未批准高把握自动接受（`auto_accepted`），当前没有该路径；若未来批准，必须新增明确独立动作和 `auto_accepted=true/user_confirmed=false` 审计语义，不得复用人工确认。
- 未做真实复杂美术/人工美术验收、长时大批量压测、Tauri 原生窗口逐按钮人工体验；未实机 Blender 4.3.2；未调用收费 API/上传资产/安装 TRELLIS.2；ad-hoc 对外分发/公证暂缓；真实测试资产底账缺样阻塞保持。
