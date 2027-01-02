# 第十一轮收尾批次 6.2 证据：retarget 预览重试必须保留 source_version_superseded 共享门禁

- 状态：**R11-B6-01、R11-B6-02 已通过独立复验并关闭；R11-B6-03 仍为“整改中 / 待监督独立复验”；批次 6 不关闭，未进入批次 7。** 本目录只记录开发侧 6.2 定向整改自测，不自行关闭监督问题。
- 基线：worktree /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0、分支 was-final-audit-batch0、HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976；保留批次 0～5.1 与批次 6/6.1 全部未提交改动；未 commit/push、未改 .supervision/、未改用户原始 GLB。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、Python 3.13、真实 headless Chrome。
- 复核依据：.supervision/ROUND11_BATCH6_1_REVIEW.md、.supervision/HANDOFF_ROUND11_BATCH6_2.md、.supervision/evidence/round11_batch6_1_review/。

## 1. 阻断残留与根因

- **R11-B6-03-R1 残留（source_version_superseded 被绕过）**：监督 retarget_retry_superseded_probe 构造 v0001 有效映射 + failed retarget_preview 任务，随后资产登记新版本 latest=v0002。普通写任务重试预检返回 source_version_superseded，但 retarget_preview 的 retry_precondition 返回 ready，POST retry 200、attempt 1→2 且真实 passed，生成 parent_version=v0001 的 v0003 candidate，而 latest 仍 v0002。
- **根因**：批次 6.1 在 retry_precondition() 的 busy 检查后、共享 latest/source_version_superseded 检查之前就调用 retarget_preview_precondition() 并提前 return；同时 retarget_preview 未按受门禁写任务处理（preconditioned 仅含 PRECONDITION_JOB_OPERATIONS），缺失资产也会落入非 preconditioned 的宽松回退。

## 2. 修复（backend/warfire_asset_studio/batch.py）

- retry_precondition() 将 retarget_preview 视为受门禁写任务：preconditioned = job_type in PRECONDITION_JOB_OPERATIONS or job_type == "retarget_preview"；缺失资产返回 asset_not_found。
- 执行顺序调整为与普通写任务一致：资产存在 → busy（asset_version_busy）→ latest/source_version_superseded → 专用门禁：
  - 当 params 冻结的 source_version 与资产 latest_version 不一致时返回 ok=false / code=source_version_superseded（recovery=library / 返回资产库重新选择最新版本），POST /api/jobs/{id}/retry 返回 409 + X-WAS-Precondition-Code: source_version_superseded，在 db.create_retry_job 之前拦截（不改 state/attempt、不建 job、不启动 Blender/Godot、不产生版本/指针/缓存）；
  - 仍为 latest 时继续调用 retarget_preview_precondition()：missing→retarget_mapping_missing、stale→retarget_mapping_stale、blocked→retarget_mapping_blocked、不支持动作→retarget_action_unsupported，均 409 且不改 state/attempt；
  - 有效映射的当前版本仍走既有重试：200、attempt+1、真实执行 passed。
- 任务列表 _job_public 的 retry_precondition 同步显示 source_version_superseded；interrupted/failed/cancelled 状态一视同仁。
- 未改动 retarget 专用门禁本身、retry API、批次执行逻辑或前序已关闭能力；R11-B6-01/B6-02 的校正落地与 R11-B6-03-R2 候选时间轴隔离完全保留。

### 修改文件清单（批次 6.2）

- 后端：backend/warfire_asset_studio/batch.py（retry_precondition 的 retarget_preview 受门禁化 + superseded 检查前置）。
- 测试：backend/tests/test_round11_batch6.py 新增 test_retry_gate_rejects_superseded_source_version_for_retarget_jobs（6→7 项）。
- 证据与文档：本目录（probes/、retarget_retry_superseded_probe.*、correction_application_probe.*、retarget_retry_gate_probe.*、candidate_timeline_target_probe.*、retarget_probe.*、chrome_retarget_ui.log、screenshots/、full_tests.log 等）、apps/warfire_asset_studio/README.md、.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md、docs/{STATUS,PROJECT_LOG}.md、docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md、round11_batch6_1/README.md（补充 6.2 说明）。
- 未修改 .supervision/、用户原始 GLB、历史 final-review/*；未 commit/push。

## 3. 监督探针等价复跑（未改内容副本置于 probes/，结果写入本目录）

- **retarget_retry_superseded_probe.py**（本轮阻断探针）：
  - latest_after_new_version=v0002（state=imported）；failed_job_frozen_source_version=v0001；
  - ordinary_writer_control_retry_gate={ok:false, code:source_version_superseded}；
  - **shared_retry_precondition={ok:false, code:source_version_superseded}**；
  - **retry_api_status=409**；jobs 2→2（retry_created_job=false）；**retried_job_final={state:failed, attempt:1, error_code:retarget_mapping_missing, result_version:null}**（attempt 1→1）；
  - latest_after_retry=v0002；versions_after_retry 仅 [v0002 imported, v0001 imported]，**无 v0003**、无 pointer。
- **retarget_retry_gate_probe.py**（既有通过路径不回退）：direct=shared={ok:false, code:retarget_mapping_missing}；retry_api_status=409；retry_created_job=false；retried_job_final={state:failed, attempt:1}（attempt 1→1）。
- **correction_application_probe.py**：checks 6/6 true（preview_height 1.799999m、height_scale_applied 0.947368、preview_hips_y 0.907030m、channels 含 translation+scale）——R11-B6-01/B6-02 已关闭能力保持。
- **candidate_timeline_target_probe.py**：original_version_put_status=409；events=[]；latest=v0001；versions=[v0001]——R11-B6-03-R2 已通过隔离保持。

## 4. 自动回归

- backend/tests/test_round11_batch6.py 由 6 项增至 **7 项**：新增 test_retry_gate_rejects_superseded_source_version_for_retarget_jobs，覆盖：
  - 资产登记新版本 latest=v0002 后，普通写任务对照与 retarget failed job 的 retry_precondition 均返回 ok=false / source_version_superseded（recovery.route=/library）；
  - 任务列表 _job_public.retry_precondition.code == source_version_superseded；
  - POST /api/jobs/{id}/retry → 409 + X-WAS-Precondition-Code: source_version_superseded；jobs 不变；state=failed、attempt 1→1；latest 仍 v0002；versions 仍 [v0002, v0001]，无 v0003；无 published pointer；
  - interrupted 状态的同一 retarget 任务：retry_precondition / POST retry 同样 source_version_superseded 409，state=interrupted、attempt 不变、jobs 不变；
  - 既有 missing / action_unsupported / stale / blocked 409 与有效映射当前版本重试 200 → 真实执行 passed（attempt+1、候选 v0002）保持（同文件另 6 项）。
- 定向运行：**Ran 7 tests in 22.083s — OK**（targeted_batch6_62.log）。test_round11_batch5.py 4/4 在完整回归中通过。

## 5. 完整回归与真实环境

- 完整 `run_tests.sh`（Mac 默认 TMPDIR，Blender 5.3.1 + Godot 4.8）→ **Ran 305 tests in 881.757s — OK（0 skipped）**，0 failure / 0 error / 0 skipped（既有 304 项全部保留 + 1 项 6.2 新回归）；`vue-tsc --noEmit` 通过、Vite **108 modules / 1.40s**。日志：`full_tests.log`。
- 定向：`test_round11_batch6.py` **7/7 OK（22.083s）**；test_round11_batch5.py 4/4 在完整回归通过。
- 真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`（retarget_probe.json/.log；候选 v0002 candidate、latest v0001、SHA-256 8f754f11… / 4,771,132 bytes、Godot scale 0.947368 / hips 0.907031 / height 1.799999、4 片段形变 passed、保留校验全真）。
- 真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`（chrome_retarget_ui.log；0 browser error；Three.js modelWorldHeight=1.8 / rootWorldY=0.907031；候选时间轴只读且退出后恢复；5 张截图 screenshots/）；`UI_SMOKE_OK`（regression_ui_smoke.log；18 屏、cards=6、0 browser error）。
- 原始只读 SHA：见 `original_sha256.txt`，52 骨 Meshy GLB 与用户 GLB/夹具/底账均未变化。
- 代码与文档卫生：`git diff --check` → DIFF_CHECK_EXIT=0；`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=142 links=825 images=1`（`docs_links.log`）。

## 6. 边界与未验证项

- R11-B6-01、R11-B6-02 已由监督独立复验通过并关闭，本轮未改动其校正/候选/保留/Godot/Three 能力与任何阈值；R11-B6-03-R2 候选时间轴隔离保持通过。
- R11-B6-03 仍为“整改中 / 待监督独立复验”；批次 6 不关闭、未进入批次 7。
- 52 骨 Meshy 仍 diagnostic_only、来源/授权 missing、不计入验收覆盖、delivery_ready=false；真实独立剑/盾/剑鞘/独立体型/宽衣农民缺样阻塞保持；12 动作仍 basic_placeholder，was_retarget_* 继承占位质量（walk 无脚 IK，最低趾 −1.611mm、60Hz 握点漂移、脚滑无批准阈值）；34 根非核心骨未驱动/透传；整体镜像/左右反向/异常比例/缺关键骨/重复骨名只阻断不自动修复；root_yaw 校正代码路径已实现但 52 骨样本 root_yaw=0°，非零 root_yaw 未实机验证。
- 未实机 Blender 4.3.2/Linux/Godot 4.7.2；未调用收费 API、上传资产、安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；对外分发/公证暂缓。
- **声明**：等待监督方基于新冻结快照重新运行 retarget_retry_superseded_probe、真实 Mac/Chrome 与全量回归后再决定是否关闭 R11-B6-03 与批次 6。

