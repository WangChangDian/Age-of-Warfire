# 第十一轮收尾批次 4.2 证据：已落库旧草稿的未确认升级绕过修复

- 状态：**R11-B4-01 已由监督独立复验通过并关闭；R11-B4-02（含 R11-B4-02-R3）、R11-B4-03 仍为“整改中 / 待监督独立复验”；批次 4 暂不关闭，暂不进入批次 5。**
- 基线：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`，保留此前全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、真实 headless Chrome。
- 批次 3 与真实测试资产治理缺样阻塞边界保持：9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`。

## 1. 根因与修改

| 残留问题 | 根因 | 修改 |
|---|---|---|
| 4.0 已落库的高把握未确认草稿被 4.1 公共前置当作可绑定（R11-B4-02-R3，阻断） | 4.0 把 `status=ready / user_confirmed=false / assessment.user_confirmed=false` 的高把握草稿写成 `assessment.can_bind=true`；4.1 `validate_draft_for_binding()` 只信持久化的 `assessment.blocked/can_bind`，未直接核验真实确认字段，也未按当前规则重算。旧草稿因此 `operation_precondition.ok=true`，`POST /api/jobs` 200 并创建 job，直到 pipeline 才以 `prebind_confirmation_required` 失败。 | `rig_calibration.py`：`PREBIND_RULE_VERSION` 从 `rig-prebind-gate-v1` 升级为 `rig-prebind-gate-v2`，并登记已知旧版本集合 `PREBIND_LEGACY_RULE_VERSIONS={rig-prebind-gate-v1}`。新增 `_recompute_draft_assessment()`（基于服务端保存的 markers / auto_markers / probe / options / views_reviewed / user_confirmed 按当前 v2 规则重新评估，并复用 `preview_options_stale` 门禁）、`_draft_provenance_issues()`（旧规则版本必须已知；顶层 `user_confirmed` 与 `assessment.user_confirmed` 必须为合法值且一致；持久化 status 必须与当前重算一致；确认草稿必须 `status=confirmed/blocked=false/can_bind=true`；未确认草稿不得写成 `status=confirmed`）、`_authoritative_draft_assessment()`（矛盾/缺失统一 fail-closed 为 `prebind_provenance_conflict`；旧未确认但字段自洽的草稿按 v2 重算得到 `can_bind=false`）。`validate_draft_for_binding()` 改为使用权威重算结果，并在成功前显式要求 `draft.user_confirmed`、`assessment.user_confirmed` 均为真且 `can_bind=true`；`draft_public()` 返回当前 v2 重算 assessment 与 `provenance_conflict` / `stored_assessment_rule_version`。4.0 未确认旧草稿在公共前置即返回 409 `prebind_confirmation_required`；字段矛盾/缺失/未知规则版本返回 409 `prebind_provenance_conflict`；恢复入口统一 `/model/rigging` + `confirm_prebind_calibration`。`update_draft()` 不再持久化“已确认但 blocked”的自相矛盾记录；已取消/被替代的终态草稿保持原公开行为。 |
| 旧缓存与新 provenance 混淆 | rig cache key 已包含 `rig_prebind_rule_version`，规则版本升级必须使旧 v1 缓存键失效；旧已确认草稿经 v2 重验通过后，manifest 必须记录 v2 规则。 | 复用既有 `pipeline.py` cache payload：`rig_prebind_rule_version` 随常量从 v1 变为 v2；旧 v1 键与 v2 键不同。`validate_draft_for_binding()` 只读重验，不回写旧证据；正式绑定结果与 manifest 的 `pre_bind_calibration.rule_version` 为 `rig-prebind-gate-v2`，保留真实 `user_confirmed=true / auto_accepted=false / views_reviewed`。 |

涉及文件：

- 生产代码：`apps/warfire_asset_studio/backend/warfire_asset_studio/rig_calibration.py`。
- 新增回归：`apps/warfire_asset_studio/backend/tests/test_round11_batch4.py`（由 11 项扩充到 **15 项**：新增 4 项 R11-B4-02-R3 / R11-B4-03-R2 升级回归）。
- 证据与文档：本目录、`apps/warfire_asset_studio/README.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`、`docs/{STATUS,PROJECT_LOG}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md`。
- 未修改前端、`.supervision/`、用户原始 GLB、历史 `final-review/*`；未 commit/push。

## 2. 新增回归与红→绿

`test_round11_batch4.py` 新增 4 项：

1. `test_legacy_4_0_unconfirmed_draft_blocks_before_job_or_blender`：构造与 4.0 实际落库一致的旧草稿（`rule_version=rig-prebind-gate-v1 / status=ready / user_confirmed=0 / assessment.user_confirmed=false / assessment.can_bind=true / blocked=false`），覆盖 `views_reviewed=[]` 与已看正侧视图但仍未确认两个变体；断言 `draft_public` 重算 `can_bind=false`、`validate_draft_for_binding` / `resolve_draft_for_pipeline` / `binding_draft_gate` / `batch.operation_precondition` 全部非 ok，`POST /api/jobs` 409 `prebind_confirmation_required` + `/model/rigging` + `confirm_prebind_calibration`，`jobs_delta=0`、版本/指针不变、外部进程调用 0、DB 旧记录未被改写；随后通过公共 PUT 显式确认，数据库与评估升级为 v2 `confirmed/can_bind=true`，重验通过。
2. `test_legacy_draft_conflicting_confirmation_provenance_fails_closed`：6 类字段矛盾/缺失变体（顶层已确认但 assessment 未确认；顶层未确认但 assessment 已确认；已确认但 `can_bind=false`；已确认但 `blocked=true`；`assessment.user_confirmed` 缺失；未知 rule_version）全部 409 `prebind_provenance_conflict`，`jobs_delta=0`、外部进程调用 0、版本/指针不变。
3. `test_legacy_4_0_confirmed_draft_recomputed_v2_and_real_bind`：真实 4.0 已显式确认落库形状（`confirmed/can_bind=true/user_confirmed=true/views_reviewed=[front,side]`）经当前 v2 重验通过并真实 Blender 5.3.1 + Godot 4.8 绑定发布 `v0002`；result/manifest 记录 `rig-prebind-gate-v2`、`user_confirmed=true`、`auto_accepted=false`、`views_reviewed=[front,side]`、试行线非门禁；DB 原始 v1 证据不被改写；捕获实际 cache payload 断言 `rig_prebind_rule_version=rig-prebind-gate-v2`、v1 键与已发布 v0002 cache key 不同、同草稿 v2 重跑可命中 v0002 缓存且无 `v0003`。
4. `test_legacy_unconfirmed_draft_retry_blocked_before_new_job_or_blender`：对引用旧未确认草稿的 failed rig job 调用 `retry_precondition` 与 `POST /api/jobs/{id}/retry`，返回 409 `prebind_confirmation_required` + 同一恢复入口，不新建/改 job、attempt 仍为 1、外部进程调用 0、版本/指针不变。

失败前（冻结 4.1 快照副本 + 新测试，未改快照本身）：`Ran 4 tests in 2.219s — FAILED (failures=1, errors=3)`；其中重试路径直接复现 `retry_precondition` 返回 `ok=true/code=ready`（红）。日志：`red_4_1_new_tests.log`。

修复后：

- 定向：`test_round11_batch4.py` **Ran 15 tests in 43.981s — OK**（日志 `targeted_round11_batch4.log`）。
- 实际新测试红→绿：上述 4 项 `FAILED (failures=1, errors=3)` → `OK`。

## 3. 监督原探针跨快照复跑

在临时目录复制监督探针 `legacy_draft_probe.py`（未写入 `.supervision/`）：

- 种子：冻结 4.0 快照 `/private/tmp/was_round11_batch4_audit_20270101_170653` 对 `mannequin_static.glb` 正常创建高把握草稿，实际落库 `user_confirmed=0 / views_reviewed=[] / assessment.status=ready / assessment.user_confirmed=false / assessment.can_bind=true / rule_version=rig-prebind-gate-v1`。
- **修复前（冻结 4.1 快照 `/private/tmp/was_round11_batch4_1_audit_20270101_192239` 打开同一 workspace）**：`operation_precondition={ok:true, code:ready}`；`POST /api/jobs` **HTTP 200**，`jobs_before=0 → jobs_after_post=1`；直到 pipeline 才失败 `prebind_confirmation_required: 绑前校准草稿尚未由用户显式确认`；`latest=v0001`、无新版本/指针。证据：`legacy_probe_4_1_red.json`、`legacy_probe_4_1_red_consume.log`、`legacy_probe_4_1_seed.log`。
- **修复后（当前工作树打开同一 workspace）**：`operation_precondition={ok:false, code:prebind_confirmation_required}`；`POST /api/jobs` **HTTP 409**，响应头 `X-WAS-Precondition-Code: prebind_confirmation_required`、`X-WAS-Recovery-Route: /model/rigging`、`X-WAS-Recovery-Action: confirm_prebind_calibration`；`jobs_before=0 / jobs_after_post=0 / jobs_after=0`；`latest_before=latest_after=v0001`，versions 仅 `[v0001 imported]`；未生成 `v0002` 或 published pointer。证据：`legacy_probe_current_green.json`、`legacy_probe_current_green_consume.log`、`legacy_probe_current_seed.log`。

## 4. 完整回归与真实环境

- `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`：**Ran 293 tests in 729.428s — OK**，0 failure / 0 error / 0 skipped；`vue-tsc --noEmit` 通过；Vite build **108 modules transformed，built in 1.15s**（仅既有 `GlbViewer` >500 kB chunk 提示）。完整日志 `full_tests.log`。
- 保留基线：4.1 的 289 项方法全部保留（含原 11 项 `test_round11_batch4`）并新增 4 项，共 293 项；未删除/跳过/xfail 或降低任何阈值。
- 真实 Mac 批量/恢复探针：`round11_batch2_recovery_probe.py` → **`ROUND11_BATCH2_REAL_PROBE_OK`**（Blender 5.3.1 + Godot 4.8；六行排除/模板、换剑、补盾重试、取消、进程中断重启、损坏缓存与换版失效；普通资产不误伤）。日志/JSON：`real_mac_probe.log`、`real_mac_probe.json`。
- 真实 Chrome 校准 UI：`round11_batch4_calibration_ui.py` → **`ROUND11_BATCH4_CALIBRATION_UI_OK`**：默认“保存绑定”仍先进入“待人工确认”可审阅遮罩，确认前无 job/v0002，确认后真实 `v0001→v0002`；manifest `pre_bind_calibration.rule_version=rig-prebind-gate-v2`、`status=confirmed`、`user_confirmed=true`、`auto_accepted=false`、`views_reviewed=[front,side]`、`manual_markers_changed=true`；1440×849/480×849/浅色布局与滚动通过，0 browser error。日志 `chrome_calibration_ui.log`，6 张截图在 `screenshots/`。
- 既有 Chrome：`ui_smoke.py` → **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；`round11_batch3_governance_ui.py` → **`ROUND11_BATCH3_GOVERNANCE_UI_OK`**；`round11_batch2_precondition_ui.py` → **`ROUND11_BATCH2_PRECONDITION_UI_OK`**。日志 `existing_chrome_ui_smoke.log`、`existing_chrome_governance.log`、`existing_chrome_precondition.log`。

## 5. 兼容、缓存与边界

- **旧数据兼容策略**：已知旧版本 `rig-prebind-gate-v1` 的字段自洽草稿按当前 v2 规则重算。真正已显式确认且重算通过者可继续绑定，结果/manifest 记录 v2 与真实确认字段，DB 原记录不自动改写；未确认旧草稿保持 `user_confirmed=0`，仅按 v2 重算 `can_bind=false` 并以 `prebind_confirmation_required` 阻断；确认字段矛盾/缺失、未知规则版本或旧语义造成的不一致一律 `prebind_provenance_conflict` 拒绝，绝不把 `user_confirmed=false` 写成 `true`。
- **缓存**：`rig_prebind_rule_version` 进入 rig cache payload 并已由 v1 升为 v2；v1 缓存键与已发布 v0002 cache key 不同；同一确认草稿按 v2 重跑可命中 v2 缓存。
- **保留 4.1 行为**：无草稿单件/批量阻断、取消/版本/SHA/模板失配、未确认草稿保持 false、默认 UI 先审阅确认、revision 缺失/过期/并发保护、`auto_accepted=false` 均由原 11 项与完整 293 项回归覆盖通过。
- **未验证/边界**：未调用收费 API、未上传资产、未安装 TRELLIS.2；未实机 Blender 4.3.2（由显式版本矩阵阻断）；未做长时大批量压测、正式复杂美术人工验收、Tauri 原生窗口逐按钮人工体验；ad-hoc 对外分发/公证暂缓。真实底账 9 路径/7 唯一 SHA/2 对重复/0 eligible/9 验收类缺样阻塞/`delivery_ready=false` 保持；缺样项保持**缺样阻塞**。
- **原始只读 SHA**（`original_sha256.txt`）：`textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，与 4.1 记录一致。
- **代码与文档卫生**：`git diff --check` → `DIFF_CHECK_OK`；`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=137 links=825 images=1`（日志 `git_diff_check.log`、`docs_links.log`）。
- **提交状态**：未 commit/push；`.supervision/` 未修改；用户原始 GLB 只读。
