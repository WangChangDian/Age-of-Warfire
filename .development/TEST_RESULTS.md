# Warfire Asset Studio · 测试结果记录
> 最近更新：2027-01-02（批次 11）。只记录实际执行过的命令与结果；未执行项明确标注。测试通过不等于监督问题已关闭。
> 当前监督状态（2027-01-02 第十一轮收尾批次 11）：批次 10（R11-B10-01/B10-02/B10-03）、批次 9、批次 8、批次 7 已由监督独立复验通过并全部关闭；**R11-B11-01/B11-02/B11-03 均为整改中 / 待监督独立复验**，批次 11 暂不关闭；完整 run_tests.sh → Ran 321 tests in 889.876s — OK（0 skipped）；vue-tsc通过、Vite 110 modules / built in 1.11s；旧交接包4+3差异保留旧包并另建新快照；Release bytes=91456554、R10-19 pycache0/digest不变、源码→三副本2414文件一致；真实底账/缺样阻塞与 delivery_ready=false 保持。




## 第十一轮收尾批次 11 实跑结果（交付包一致性与文档；2027-01-02；R11-B11-01/B11-02/B11-03 整改中 / 待监督独立复验；批次 11 不关闭）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 只读HANDOFF/审计清单 | `scripts/round11_batch11_inventory.py` | `ROUND11_BATCH11_INVENTORY_OK`；主91/4差异、UI27/3差异、baseline45/0、diff7行、交接101文件、审计12文件；全部裁决保留旧包 | `inventory_summary.json`、`handoff_diff.csv`、`handoff_snapshot.csv`、`audit_snapshot.csv`、`logs/inventory.log` |
| 新版本交付快照 | `scripts/round11_batch11_delivery.py` | `ROUND11_BATCH11_DELIVERY_OK`，2655条SHA-256；`source_snapshot_sha256.txt`、`delivery_manifest.json`、`SHA256SUMS` | `delivery/round11-batch11-2027-01-02/`、`logs/delivery_manifest_build.log` |
| Release构建 | `scripts/build_app.sh release` | `WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`；`WAS_RELOCATED_SMOKE_OK`；strict codesign valid | `logs/build_app_release.log`、`logs/codesign_verify.log` |
| R10-19/搬迁安全复核 | `package_verify.py dist/app --smoke`（真实 Blender 5.3.1 绑定） | `WAS_BUNDLE_VERIFY_OK ...`；`WAS_RELOCATED_BLENDER_BIND_OK files=2414 digest=88c88463…f0b4b5 pycache=0`；`WAS_RELOCATED_SMOKE_OK` | `logs/package_verify_smoke.log` |
| 源码→产物→安装副本 | `package_source_sync.py --self-test`/`--bundle dist --installed tmp`；全App快照脚本 | `WAS_SOURCE_SYNC_SELFTEST_OK cases=4`；后端 **41/41**（dist/installed）；target/dist/installed 三副本2414 files/0 symlinks/digest `88c88463…f0b4b5` | `logs/source_sync.json`、`logs/source_sync_selftest.log`、`logs/full_app_sync.json`、`logs/install_temp.log` |
| 批次11契约单测 | `test_round11_batch11.py -v` | 3/3 — 清单4+3/保留旧包、新快照SHA/产物、批次11文档与ui54口径 | `logs/batch11_unit.log` |
| 完整后端+前端 | `apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 5.3.1/4.8 默认TMPDIR） | **Ran 321 tests in 889.876s — OK（0 skipped）**；vue-tsc通过、Vite 110 modules / built in 1.11s；既有318项保留+3项新回归、0删除/0 skipped | `logs/full_run_tests.log` |

## 历史第十一轮收尾批次 10 实跑结果（监督后续已复验通过并关闭 R11-B10-01/B10-02/B10-03，批次 10 正式关闭；以下保留当轮自测）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 批次10契约单测 | `unittest ...test_round11_batch10 -v` | Ran 3 tests in 0.001s — OK（预处理边界/相机/候选语义、通知、54术语） | `test_round11_batch10.py` |
| 真实Chrome聚焦回归 | `tests/round11_batch10_ui.py` | **ROUND11_BATCH10_UI_OK**，63 screenshots / 52 layouts / 0 browser error；空库/加载/错误重连、13页×4布局、真实修复候选边界、通知/术语54/长名称 | `chrome_ui_probe.json`、`logs/chrome_ui_probe.log`、`screenshots/chrome_*` |
| 真实Tauri/WKWebView | `tests/round11_batch10_wkwebview.py` | **ROUND11_BATCH10_WKWEBVIEW_OK**，52场景/60截图/54术语；macOS27.3.1 arm64/WebKit22626；隔离workspace+bundled Python；相机/通知/键盘/480抽屉/错误态 | `wkwebview_probe.json`、`logs/wkwebview_probe.log`、`logs/wkwebview_ax/*.json`、`screenshots/wkwebview_*` |
| 既有Chrome UI | `ui_smoke.py` / `a11y_ui.py` / `round11_batch2_precondition_ui.py` / `round11_batch3_governance_ui.py` / `round11_batch4_calibration_ui.py` | `UI_SMOKE_OK` 18屏 cards=6 0error；`A11Y_UI_OK`；precondition/governance/calibration UI OK | `logs/{ui_smoke,a11y_ui,round11_batch2_precondition_ui,round11_batch3_governance_ui,round11_batch4_calibration_ui}.log`、`screenshots/ui_smoke_*` |
| Release构建 | `scripts/build_app.sh release` | `WAS_APP_READY dist/Warfire Asset Studio.app`；`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 bytes=91456554`；`WAS_RELOCATED_SMOKE_OK`；strict codesign通过 | `logs/build_app_release.log` |
| 完整后端+前端 | `apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 5.3.1/4.8 默认TMPDIR） | **Ran 318 tests in 934.261s — OK（0 skipped）**；vue-tsc通过、Vite 110 modules / built in 1.58s；既有315项保留+3项新回归、0删除/0 skipped | `logs/full_run_tests.log` |

## 历史第十一轮收尾批次 9 实跑结果（监督后续已复验通过并关闭 R11-B9-01/B9-02/B9-03，批次 9 正式关闭；以下保留当轮自测）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 批次 9 单元/负例 | `python -m unittest -v tests.test_round11_batch9` | Ran 5 tests in 4.712s — OK；真实 56MB/40k 文件字节/SHA/几何、紧凑 accessor path、内容变化缓存失效、流式导入大小上限/空文件/临时清理、前端生命周期接线 | `logs/batch9_unit.log` |
| 真实 Mac/Chrome 基准与生命周期 | `tests/round11_batch9_probe.py`（临时 workspace + Chrome，真实 56MB 建筑/40k 角色） | **ROUND11_BATCH9_REAL_PROBE_OK 21/21 checks**；大建筑 58,814,128B / 2,450,558 面；后端峰值 595.83MB、重复大文件导入 0.05s、详情缓存 0.074s；冷预览 477.86ms、Inspect 217.18ms；5 标签 20 次切换 avg 23.79ms / max 102.50ms；backend/Chrome RSS、JS heap、DOM nodes、RAF/renderer/cache/WebSocket/Blob URL 曲线；后台停绘 delta 0；动画 audio stop、draft/playhead/相机恢复；缓存淘汰 8 次；错误/取消/刷新清理 | `probe.json`、`performance_samples.csv`、`stage_samples.csv`、`logs/probe.log`、`screenshots/was_round11_batch9_*` |
| 真实 Chrome UI 冒烟 | `tests/ui_smoke.py` | **UI_SMOKE_OK**，18 屏 / cards=6 / 0 browser error | `logs/ui_smoke.log`、`screenshots/ui_smoke_*` |
| 小模型既有内存探针 | `tests/memory_probe.py`（5 标签 20 切换） | **MEMORY_PROBE_OK**；5 blob URL、0 active RAF/audio、5 resident loaders | `logs/memory_probe_small_5tabs_20switches.log` |
| 前端构建 | `npm run typecheck && npm run build` | vue-tsc 通过，Vite 109 modules / built in 1.09s | `logs/frontend_build.log`、`logs/full_run_tests.log` |
| 完整后端 + 前端 | `apps/warfire_asset_studio/scripts/run_tests.sh`（默认 TMPDIR，Mac 5.3.1/4.8） | **Ran 315 tests in 884.746s — OK（0 skipped）**；既有 310 项未删除/未跳过 + 5 项新回归 | `logs/full_run_tests.log` |
| 只读 SHA / 代码与文档检查 | 只读大/小夹具、用户原始 GLB、底账 SHA；`git diff --check`；`python3 tools/check_docs_links.py` | `READ_ONLY_SHA_OK=True`；见日志 | `sha256_verify.log`、`original_sha256.txt`、`git_diff_check.log`、`docs_links.log` |

- 结果：R11-B9-01/02/03 保持**整改中 / 待监督独立复验**；未 commit/push、未改 `.supervision/` 或用户原始 GLB；未设新产品毫秒/MB 硬门槛；56MB/40k 仅性能输入，未减面/扁平化。
- 边界：真实底账 9/7/2/0/9 缺样阻塞、`delivery_ready=false`；52 骨 Meshy `diagnostic_only`、12 动作 `basic_placeholder`；未实机 Linux/4.3.2/Godot 4.7.2；未调用收费 API/上传/TRELLIS.2；旧 `frontend_remediation_ui.py` 在现行 `was_bone_rest v2` 门禁处失败（见 `logs/legacy_frontend_remediation_ui.log`，非 315 项回归）。

> 以下批次 8 及更早记录为历史当轮自测；批次 8、批次 7 已由监督独立复验通过并关闭。

## 第十一轮收尾批次 8 实跑结果（同版本双产物渲染导出闭环；2027-01-02；监督后续已复验通过并关闭 R11-B8-01/B8-02/B8-03，批次 8 正式关闭）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 批次 8 专项（最终代码含锚点） | `python -m unittest -v tests.test_round11_batch8` | Ran 2 tests in 65.832s — OK；覆盖动态 96 帧/事件音效不重绘/8 色/双报告/静态单帧/单环节失败重试/遮罩回滚/缓存与清单篡改 | `logs/b8_after_anchor.log` |
| P3 渲染既有回归 | `python -m unittest -v tests.test_p3_render` | Ran 6 tests in 89.174s — OK（首轮暴露缓存命中回归见 `logs/p3_dynamic_debug.log`，修复后全绿） | `logs/p3_full_after_anchor.log` |
| Round5 渲染/缓存/遮罩回归 | `python -m unittest -v tests.test_round5_render` | Ran 17 tests in 13.930s — OK | `logs/round5_render_after_anchor.log` |
| 真实 Mac 双产物探针 | `tests/round11_batch8_dual_export_probe.py`（临时 workspace，Blender 5.3.1 + Godot 4.8） | **ROUND11_BATCH8_REAL_PROBE_OK**；静态 1 帧 32×32，动态 8×12=96 帧 768×512；96/96 帧禁染/可染；Godot v2/v3 实测；`read_only_unchanged=true`；证据副本 34 项校验通过 | `probe.json`、`logs/probe.log`、`artifacts/**` |
| 真实 Chrome 导出/失败恢复 | `tests/round11_batch8_export_ui.py`（1440×849/480×849/浅色/阵营色，0 browser error） | **ROUND11_BATCH8_EXPORT_UI_OK**；下载 6 个双产物并核对 SHA；篡改 GLB 后直接显示原因且无旧文件下载，恢复后成功重新导出 | `round11_batch8_export_ui.json`、`logs/chrome_export_ui.log`、`screenshots/was_round11_batch8_*` |
| 真实 Chrome UI 冒烟 | `tests/ui_smoke.py` | **UI_SMOKE_OK**，18 屏 / cards=6 / 0 browser error | `logs/ui_smoke.log`、`screenshots/ui_smoke_*` |
| 前端构建 | `npm run typecheck && npm run build`（完整脚本内复跑） | vue-tsc 通过，Vite 108 modules / built in 1.13s | `logs/frontend_typecheck.log`、`logs/full_run_tests.log` |
| 完整后端 + 前端 | `apps/warfire_asset_studio/scripts/run_tests.sh`（默认 TMPDIR，Mac 5.3.1/4.8） | **Ran 310 tests in 936.454s — OK（0 skipped）**；既有 308 项未删除/未跳过 + 2 项新回归 | `logs/full_run_tests.log` |
| 只读 SHA / 代码与文档检查 | 只读原 GLB/夹具/底账 SHA 核对；`git diff --check`；`python3 tools/check_docs_links.py` | `READ_ONLY_SHA_OK=True`；见对应日志 | `sha256_verify.log`、`original_sha256.txt`、`git_diff_check.log`、`docs_links.log` |

- 结果：所有新增事项仍为**整改中 / 待监督独立复验**；未 commit/push、未改 `.supervision/` 或用户原始 GLB；开发夹具仅行为回归，不代表正式授权复杂美术验收。
- 边界：真实底账 9/7/2/0/9 缺样阻塞、`delivery_ready=false`；52 骨 Meshy `diagnostic_only`、12 动作 `basic_placeholder`；未实机 Linux/4.3.2/Godot 4.7.2；未调用收费 API/上传/TRELLIS.2；未做长时压测/正式美术人工验收/Tauri 原生逐按钮。

> 以下批次 7.1 及更早记录为历史当轮自测；批次 7（含 7.1）后续已由监督独立复验通过并全部关闭。

## 第十一轮收尾批次 7.1 实跑结果（旧报告缺失转向测量字段不得显示为 0；2027-01-02；监督后续已复验通过并关闭 R11-B7-01/B7-02/B7-03，批次 7 正式关闭）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 真实 Chrome 旧报告回归（红） | round11_batch7_1_legacy_report_ui.py，隔离 workspace 真实合成后移除持久化报告两个旋转字段 | 修复前 FAIL：UI 显示“转向跟随误差 0.000° / 转向 0.00°”；ui_labels_legacy_missing_as_unmeasured=false；browser_errors=[] | red_b7_03_legacy_report_ui.log、before_fix_legacy_report_ui.json、screenshots/before_fix_* |
| 真实 Chrome 旧报告回归（绿） | 同上，修复后运行；并继续移除位置/根运动字段验证兜底、点击“合成并验证”重新生成报告 | ROUND11_BATCH7_1_LEGACY_UI_OK：旧报告显示未测量/旧报告/重新合成，不出现 0.000°/0.00°；其它缺失字段同样未测量；已测位置/根运动/轮轴字段保留；重新合成恢复 1.73e-5°/45.00°；browser_errors=[] | green_b7_03_legacy_report_ui.log、after_fix_legacy_report_ui.json、screenshots/after_fix_* |
| 新报告 Chrome 骑乘页 | round11_batch7_mounts_ui.py（容量/姿态/根运动/转向/轮轴证据/第三乘员/刷新/480px/浅色） | ROUND11_BATCH7_MOUNTS_UI_OK，0 browser error | green_b7_1_mounts_ui.log、screenshots/was_round11_batch7_mounts_* |
| 真实 Chrome UI 冒烟 | ui_smoke.py | UI_SMOKE_OK，18 屏 / cards=6 / 0 browser error | green_b7_1_ui_smoke.log、screenshots/ui_smoke_05_mounts.png |
| 真实 Mac 组合 probe | round11_batch7_mount_probe.py | ROUND11_BATCH7_REAL_PROBE_OK；seat 0.6374359m / 44.99998° / 1.73e-05°；read_only_unchanged=true | mount_probe.json、mount_probe.log |
| 前端构建 | npm run typecheck && npm run build | vue-tsc 通过，Vite 108 modules / built in 1.15s（单独构建）；完整脚本内 build 1.60s | green_b7_1_frontend_build.log、full_tests.log |
| 完整后端 + 前端 | apps/warfire_asset_studio/scripts/run_tests.sh（默认 TMPDIR） | Ran 308 tests in 965.357s — OK（0 skipped）；vue-tsc 通过，Vite 108 modules / built in 1.60s | full_tests.log |

- 结果：只修前端证据呈现，不改 Blender/Godot 组合实现、阈值与既有 308 项测试；旧报告保持只读并标未测量；重新合成产生的新报告恢复正常数字；未 commit/push、未改 .supervision/ 或原始 GLB。
- 边界：开发夹具仅行为回归，不是正式授权马/象/车；真实底账 9/7/2/0/9 缺样阻塞、delivery_ready=false；未实机 Linux/4.3.2/Godot 4.7.2；未调用收费 API/上传/TRELLIS.2；未做长时压测/正式美术人工验收/Tauri 原生逐按钮验收。

> 以下批次 7.0 记录为历史当轮自测；R11-B7-01/B7-02 后续已关闭，R11-B7-03 转入 7.1。

## 第十一轮收尾批次 7 实跑结果（骑乘/战车 Mac 复现与组合验收；2027-01-02；批次 6 已关闭；R11-B7-01/R11-B7-02/R11-B7-03 仍为整改中 / 待监督独立复验；批次 7 未关闭）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| R11-B7-01 Mac 复现 | Mac arm64 + Blender 5.3.1 + Godot 4.8 单独运行 test_p5_mounts.test_real_action_copy_root_motion_evaluator、test_round5_mounts.test_real_blender_compose_rejects_bad_second_rolling_action、test_round5_mounts.test_real_godot_rejects_pose_error_and_bad_second_rolling_action | 3/3 OK：5.527s / 2.361s / 13.045s；Linux 环境/夹具差异，Mac 未复现 | repro_b7_01_*.log |
| 红→绿定向回归 | test_round11_batch7.py（终态再组合、容量/换人/移除/第三乘员、真实根运动/转向/轮轴） | 修复前 3 个 RED（200 vs 409、200 vs 400、缺字段）；修复后 3/3 OK，17.839s | red_b7_*.log、green_b7_targeted.log |
| 真实 Mac 组合 probe | round11_batch7_mount_probe.py（horse/elephant/chariot + swapped + turn-derived + negatives） | ROUND11_BATCH7_REAL_PROBE_OK；read_only_unchanged=true；seat 0.6374359m / 44.99998° / 1.73e-05°；wheel 359.99848°/359.99917°；terminal 409 jobs/files 不变 | mount_probe.json、mount_probe.log、artifacts/ |
| 真实 Chrome 骑乘页 | round11_batch7_mounts_ui.py（容量/姿态/根运动/转向/轮轴证据/第三乘员/刷新/480px/浅色） | ROUND11_BATCH7_MOUNTS_UI_OK，0 browser error；ui_smoke.py → UI_SMOKE_OK，18 屏 / 0 error | chrome_mounts_ui.log、ui_smoke.log、screenshots/ |
| 完整后端 + 前端 | apps/warfire_asset_studio/scripts/run_tests.sh（默认 TMPDIR） | Ran 308 tests in 844.555s — OK（0 skipped）；vue-tsc 通过，Vite 108 modules / 1.18s；既有 305 项保留、+3 项新回归 | full_tests.log |
| 首次全量失败与修正 | full_tests_first_attempt_failed.log（test_round3_core...test_mount_profile_api_rejects_empty_wheel_config_for_vehicle 因 _upsert_profile 过早要求版本） | 修正后 test_round3_core... + test_round11_batch7.py 4/4 OK 17.722s；第二次完整 308 OK | green_b7_after_full_fix.log、full_tests.log |
| 受影响的既有机理 | test_p5_mounts.py、test_round5_mounts.py | 11/11 OK 55.103s、8/8 OK 17.381s | green_b7_p5_mounts.log、green_b7_round5_mounts.log |

- 边界：仅开发夹具行为回归（fixture=true / data_grade=development_fixture），不是正式授权马/象/车；真实资产底账 9 路径 / 7 唯一 SHA / 2 重复 / 0 eligible / 9 缺样阻塞 / delivery_ready=false 保持；52 骨 Meshy 仍 diagnostic_only，12 动作仍 basic_placeholder；未调用收费 API、未上传、未安装 TRELLIS.2；未实机 Linux/Blender 4.3.2/Godot 4.7.2；未做长时压测、正式美术人工审核、Tauri 原生逐按钮验收；未 commit/push、未改 .supervision/ 或原始 GLB。

> 以下批次 6/6.1/6.2 测试记录为历史当轮自测；监督后续已关闭批次 6。

## 第十一轮收尾批次 6.2 实跑结果（retarget 预览重试保留 source_version_superseded 共享门禁；2027-01-01；R11-B6-01/B6-02 已关闭；R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 监督探针等价：superseded | 副本 retarget_retry_superseded_probe.py（v0001 有效映射+failed retarget 任务，登记 latest=v0002） | latest_after_new_version=v0002（imported）；ordinary_writer_control={ok:false, source_version_superseded}；**shared_retry_precondition={ok:false, code:source_version_superseded}**；**retry_api_status=409**；jobs 2→2；retried_job_final={state:failed, attempt:1, error_code:retarget_mapping_missing, result_version:null}；latest_after_retry=v0002；versions 仅 [v0002 imported, v0001 imported]，无 v0003/pointer | `retarget_retry_superseded_probe.{json,log}` |
| 监督探针等价：既有保持 | retarget_retry_gate_probe / correction_application_probe / candidate_timeline_target_probe 副本 | retry(missing)：direct=shared=retarget_mapping_missing、retry_api 409、attempt 1→1、retry_created_job=false；correction checks 6/6 true（preview_height 1.799999m / height_scale 0.947368 / hips 0.907030m / translation+scale 通道）；candidate timeline PUT 409 / events=[] / revision 0 / versions=[v0001] | `retarget_retry_gate_probe.*`、`correction_application_probe.*`、`candidate_timeline_target_probe.*` |
| 新增回归 | `PYTHONPATH=$PWD .venv/bin/python -m unittest tests.test_round11_batch6 -v`（cwd apps/warfire_asset_studio/backend） | **Ran 7 tests in 22.083s — OK**（原 6 项 + test_retry_gate_rejects_superseded_source_version_for_retarget_jobs：failed+interrupted、普通写任务对照、_job_public.retry_precondition、POST retry 409、attempt/state/jobs/versions/latest 不变、无 v0003/pointer） | `targeted_batch6_62.log` |
| 真实 Mac 批 6 探针 | `round11_batch6_retarget_probe.py --output docs/warfire_asset_studio/evidence/round11_batch6_2/retarget_probe.json` | **`ROUND11_BATCH6_REAL_PROBE_OK`**：候选 v0002 candidate、latest v0001、SHA-256 8f754f11… / 4,771,132 bytes；Godot scale 0.947368 / hips 0.907031 / height 1.799999；4 片段形变全部 passed；保留校验全真 | `retarget_probe.{json,log}`、`artifacts/` |
| 真实 Chrome 批 6 UI | `WAS_R11_B6_SCREEN_DIR=.../round11_batch6_2/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch6_retarget_ui.py` | **`ROUND11_BATCH6_RETARGET_UI_OK`**（0 browser error）：Three.js modelWorldHeight=1.8 / rootWorldY=0.907031；候选期间时间轴只读、PUT 409、原 v0001 was_retarget_walk events=[]/revision 0；退出后原 Walking 事件保存 revision 1；缺前臂负例保持；480+light 截图 | `chrome_retarget_ui.log`、`screenshots/` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 305 tests in 881.757s — OK（0 skipped）**（既有 304 项全部保留 + 1 项 6.2 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed / built in 1.40s** | `full_tests.log` |
| 真实 Chrome 回归 | `ui_smoke.py` | `UI_SMOKE_OK`（18 屏、cards=6、0 browser error） | `regression_ui_smoke.log` |
| 原始只读 SHA | `shasum -a 256` 52 骨 Meshy GLB、用户两份 GLB、mannequin 夹具、资源底账 | 未变化（Meshy df7ccca1…b5655、textured 31ba6714…efe8、white 22699fb8…1291、mannequin_static 907763b8…e25a、mannequin_rig 465e5fb0…373e、ledger aec0ef60…c82a） | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | 见 `git_diff_check.log`、`docs_links.log` | `git_diff_check.log`、`docs_links.log` |

**状态**：R11-B6-01、R11-B6-02 已由监督独立复验通过并关闭；R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7。等待监督方基于新冻结快照独立复验。

## 第十一轮收尾批次 6.1 实跑结果（校正实际应用、retry 门禁、候选时间轴隔离；2027-01-01；R11-B6-01/R11-B6-02/R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 监督探针等价：correction | 副本 correction_application_probe.py（PREVIEW=evidence/round11_batch6_1/artifacts/retarget_preview_v0002.glb） | **checks 6/6 true**：source_height 1.9 → preview_height 1.799999、height_scale_actually_applied 0.947368、preview_hips_y 0.907030（−0.050391）、mesh_y_bounds [−3.94e-9, 1.799999]、channels idle {rotation 3, translation 1, scale 1} / walk {rotation 4, translation 1, scale 1} | `correction_application_probe.{json,log}` |
| 监督探针等价：retry gate | 副本 retarget_retry_gate_probe.py | direct_retarget_gate={ok:false, retarget_mapping_missing}；**shared_retry_precondition={ok:false, retarget_mapping_missing}**；**retry_api_status=409**；attempt 1→1；state failed；jobs 1→1；retry_created_job=false | `retarget_retry_gate_probe.{json,log}` |
| 监督探针等价：candidate timeline | 副本 candidate_timeline_target_probe.py | **original_version_put_status=409**；original_version_timeline {source:manifest_default, events:[]}；latest v0001；versions [v0001] | `candidate_timeline_target_probe.{json,log}` |
| 新增/修改回归 | `PYTHONPATH=$PWD .venv/bin/python -m unittest tests.test_round11_batch6 -v`（cwd apps/warfire_asset_studio/backend） | **Ran 6 tests in 21.189s — OK**（4 项原有 + retry 门禁 + timeline API 拒绝；正例新增 applied correction/world bounds/wrapper/通道断言）；`test_round11_batch5.py` 4/4 OK（无 idle 片段残留事件夹具改直接写 DB 旧行） | `targeted_batch6_61.log` |
| 真实 Mac 批 6 探针 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch6_retarget_probe.py --output docs/warfire_asset_studio/evidence/round11_batch6_1/retarget_probe.json` | **`ROUND11_BATCH6_REAL_PROBE_OK`**：候选 v0002 state=candidate、latest v0001、无 pointer；产物 SHA-256 `8f754f11…` / 4,771,132 bytes；applied wrapper WAS_RetargetCorrection（scale 0.947368、translation 0、rotation 0）；measured preview_height 1.799999m / hips 0.907030m；Godot 4.8 实测 scale 0.947368 / height 1.799999m / hips 0.907031m；4 片段形变全部 passed；保留校验全真 | `retarget_probe.{json,log}`、`artifacts/` |
| 真实 Chrome 批 6 UI | `WAS_R11_B6_SCREEN_DIR=.../round11_batch6_1/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch6_retarget_ui.py` | **`ROUND11_BATCH6_RETARGET_UI_OK`**（0 browser error）：Three.js modelWorldHeight=1.8 / rootWorldY=0.907031；校正应用文案显示；候选期间 timeline-readonly=true、保存/新增 disabled、PUT 409、原 was_retarget_walk timeline events=[]/revision 0；退出候选 readonly=false、原 Walking 新增并保存事件成功（revision 1、source=stored）；was_retarget_walk 原版本仍空；缺前臂负例保持；480+light 截图 | `chrome_retarget_ui.log`、`screenshots/` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 304 tests in 867.042s — OK（0 skipped）**（既有 302 项全部保留 + 2 项 6.1 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed / built in 1.48s** | `full_tests.log` |
| 真实回归 | `ui_smoke.py`；`round11_batch5_animation_ui.py`；`round11_batch5_real_probe.py`；`round11_batch2_recovery_probe.py`；`round11_batch4_calibration_ui.py` | `UI_SMOKE_OK`；`ROUND11_BATCH5_ANIMATION_UI_OK`；`ROUND11_BATCH5_REAL_PROBE_OK`；`ROUND11_BATCH2_REAL_PROBE_OK`；`ROUND11_BATCH4_CALIBRATION_UI_OK` | `regression_*.log` |
| 原始只读 SHA | `shasum -a 256` 52 骨 Meshy GLB、用户两份 GLB、mannequin 夹具、资源底账 | 未变化（Meshy df7ccca1…b5655、textured 31ba6714…efe8、white 22699fb8…1291、mannequin_static 907763b8…e25a、mannequin_rig 465e5fb0…373e、ledger aec0ef60…c82a） | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | 见 `git_diff_check.log`、`docs_links.log` | `git_diff_check.log`、`docs_links.log` |

**状态**：R11-B6-01、R11-B6-02、R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7。等待监督方基于新冻结快照独立复验。

## 第十一轮收尾批次 6 实跑结果（异构骨架静态语义映射与标准动作重定向预览；2027-01-01；R11-B6-01/R11-B6-02/R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 5（含 5.1）、批次 4 已由监督独立复验关闭；批次 6 未关闭、未进入批次 7）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 新增回归 | cwd `apps/warfire_asset_studio/backend`；`PYTHONPATH=$PWD .venv/bin/python -m unittest tests.test_round11_batch6 -v`（真实 Godot 4.8） | **Ran 4 tests in 13.086s — OK**（52 骨正例/映射 CAS/候选不发布/保留校验/Godot 形变/FK 接地/缓存；缺关键骨/重复骨名/左右名称互换/异常比例负例；内容/版本/源骨集合/规则 stale；标准 18 骨不回退） | `round11_batch6_targeted.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 302 tests in 855.316s — OK（0 failure/error/skipped）**（既有 298 项全部保留 + 4 项 R11-B6 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed / built in 1.62s** | `full_tests.log` |
| 真实 Mac 批 6 探针 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch6_retarget_probe.py --output docs/warfire_asset_studio/evidence/round11_batch6/retarget_probe.json` | **`ROUND11_BATCH6_REAL_PROBE_OK`**：52 骨 mapped 18/18、34 透传；候选 v0002 state=candidate、latest v0001、无 pointer；manifest actions=[Running, Walking, was_retarget_idle, was_retarget_walk]；产物 SHA-256 `79dd392c…` / 4,769,488 bytes；保留校验 7 项全真 + 原二进制前缀 SHA 前后一致；Godot 4 片段全 passed（1.4152 / 0.7753 / 0.0373 / 0.6460 m）；缺前臂 409 `retarget_mapping_blocked`、jobs_delta=0、versions 仅 v0001 | `retarget_probe.json`、`retarget_probe.log`、`mapping_report.json`、`artifacts/` |
| 真实 Chrome 批 6 UI | `WAS_R11_B6_SCREEN_DIR=.../round11_batch6/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch6_retarget_ui.py` | **`ROUND11_BATCH6_RETARGET_UI_OK`**：面板 18/18、34 透传分类、校正/接地摘要；保存映射 missing→current；walk 预览 → 候选 v0002（预览候选未发布）→ Three.js 真实播放 `was_retarget_walk`（时间采样 0.0→0.2666→0.5166→0.7665→循环，非根旋转 3.3201°，lifecycle running）；退出候选原 Walking 播放 0.0167→…→1.0333；缺前臂负例 16/18、阻断项 forearm.L missing/hand.L parent_unmapped、标准动作全禁用、原 Walking 可播放（0→1.0333）、无 job/版本/pointer；0 browser error；480×849 + light 截图 | `chrome_retarget_ui.log`、`screenshots/` |
| 真实回归 | `ui_smoke.py`；`round11_batch5_animation_ui.py`；`round11_batch5_real_probe.py`；`round11_batch2_recovery_probe.py`；`round11_batch4_calibration_ui.py` | `UI_SMOKE_OK`（18 屏、cards=6、0 browser error）；`ROUND11_BATCH5_ANIMATION_UI_OK`；`ROUND11_BATCH5_REAL_PROBE_OK`；`ROUND11_BATCH2_REAL_PROBE_OK`；`ROUND11_BATCH4_CALIBRATION_UI_OK` | `regression_*.log` |
| 原始只读 SHA | `shasum -a 256` 52 骨 Meshy GLB、用户两份 GLB、mannequin 夹具、资源底账 | `Meshy_52 df7ccca1…b5655`、`textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`（前后一致未变化） | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | 见证据目录 `git_diff_check.log`、`docs_links.log` | `git_diff_check.log`、`docs_links.log` |

**状态**：R11-B6-01、R11-B6-02、R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7。等待监督方基于新冻结快照独立复验。

## 历史第十一轮收尾批次 5.1 实跑结果（监督复验通过并关闭，批次 5 正式关闭；2027-01-01）：派生时间轴事件缓存一致性与 Godot 动画验证规则版本 v3

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 监督探针：修复前（red） | 临时副本 `probes/{timeline_cache_probe,equip_timeline_cache_probe,history_inventory_legacy_probe,preview_candidate_timeline_probe}.py`（输出写本目录，未改 `.supervision/`） | actions E1→E2 后相同请求 `{state:passed, version:v0003, cache_hit:true}`，v0003 仍为 E1；equip `{version:v0002, cache_hit:true}` 仍为 E1；`current_rule_version=godot-animation-coverage-v2`、旧 v2 manifest `recheck_required=false, reasons=[]`；preview 候选无事件、confirm 409、state 保持 candidate | `red/*.json`、`red_*.log` |
| 监督探针：修复后（green） | 同上副本复跑 | actions → `{state:passed, version:v0004, cache_hit:false}`，v0004 事件 `E2-source-edited / target {v:2}`、`source=stored`、latest v0004；equip → `{version:v0003, cache_hit:false}`，v0003 事件 `E2-equip-source-edited / target {v:2}`；`current_rule_version=godot-animation-coverage-v3`、旧 v2 manifest `recheck_required=true`（legacy + animation_v3_evidence_missing:action_details/action_event_validation/clip_metadata/import_fps）；preview 边界不变（候选无事件、confirm 409、candidate） | `green/*.json`、`green_*.log` |
| 新增回归红测（修复前） | cwd `apps/warfire_asset_studio/backend`；`PYTHONPATH=$PWD/backend .venv/bin/python -m unittest tests.test_round11_batch5.Round11Batch5ActionLibraryTests.test_equip_timeline_event_cache_invalidation_and_recovery tests.test_round11_batch5.Round11Batch5ActionLibraryTests.test_actions_timeline_event_cache_invalidation_and_recovery -v` | **Ran 2 tests in 19.771s — FAILED (failures=2)**：两处 `AssertionError: 'manifest_default' != 'stored'`（publish 后 wiped timeline 的 cache-hit 重试未补齐事件） | `red_new_tests.log` |
| 新增历史清单回归红测（修复前） | `PYTHONPATH=$PWD/backend .venv/bin/python -m unittest tests.test_round8_history_inventory -v` | 新测试 `test_animation_rule_v3_and_new_evidence_are_required_for_actions_and_equip` FAIL：旧 v2 manifest `recheck_required=False / reasons=[] / godot_rule_version=godot-animation-coverage-v2`；原只读 inventory 测试 ok（终端摘要，原始日志未落盘） | 终端摘要（见证据 README §3） |
| 新增回归绿测（修复后） | 同上两条 batch5 新回归 | **Ran 2 tests in 63.742s — OK** | `green_new_tests.log` |
| R11-B5.1 定向回归 | `PYTHONPATH=$PWD/backend .venv/bin/python -m unittest tests.test_round11_batch5 tests.test_round8_history_inventory -v`（真实 Blender 5.3.1 + Godot 4.8） | **Ran 6 tests in 85.346s — OK**（batch5 4 项：既有 2 + 新增 2；history 2 项：既有 1 + 新增 1） | `targeted_batch5_51.log` |
| 受影响旧回归 | `test_round8_actions_preserve tests.test_round8_animation_gate`；`test_round2_core tests.test_round3_core` | **Ran 15 tests in 162.366s — OK**；**Ran 22 tests in 18.236s — OK**（既有 v2→v3 断言同步更新，未删除测试） | `targeted_r8.log`、`targeted_r2_r3.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 298 tests in 807.880s — OK（0 failure/error/skipped）**（既有 295 项全部保留 + 3 项 R11-B5.1 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed / built in 1.09s**（仅既有 GlbViewer >500 kB 提示） | `full_tests.log` |
| 真实 Mac 批次 5 探针 | `apps/warfire_asset_studio/tests/round11_batch5_real_probe.py --output docs/warfire_asset_studio/evidence/round11_batch5_1/real_probe.json` | **`ROUND11_BATCH5_REAL_PROBE_OK`**：baseline 12 动作全部真实 Blender 5.3.1 + Godot 4.8（godot.rule_version=v3），0.72 均匀缩放副本仅尺度验证 6 动作；draw_weapon 13/13 帧烘焙误差 1.79e-7、结束后 hand.R 脱离 1.7467m、switch_continuity_ok=true；帧对齐握点漂移最大 1.81e-6m；60Hz 插值漂移仍作为占位局限；two_handed 409 | `real_probe.log`、`real_probe.json` |
| 真实 Mac 普通资产回归 | `apps/warfire_asset_studio/tests/round11_batch2_recovery_probe.py --output .../real_recovery_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**（六行/换剑/补盾重试/取消/中断重启/损坏缓存/换版） | `real_recovery_probe.log`、`real_recovery_probe.json` |
| 真实 Chrome 新 UI | `WAS_R11_B5_SCREEN_DIR=.../round11_batch5_1/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch5_animation_ui.py` | **`ROUND11_BATCH5_ANIMATION_UI_OK`**：多选 5 动作→单独试播 elbow_test 且选中保持 5→应用 v0004→重开 7 片段（attack/block/draw_weapon/elbow_test/idle/manual_wave/walk）；握点/切换/事件证据齐全；原地预览关闭 1.000000m → 开启 0.000000m、非根旋转 60.1852° 保留；0 browser error | `chrome_animation_ui.log`、`screenshots/*.png` |
| 既有 Chrome 回归 | `ui_smoke.py`；`round11_batch4_calibration_ui.py` | **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；**`ROUND11_BATCH4_CALIBRATION_UI_OK`**（v2 pre-bind manifest、1440×849/480×849/浅色、latest v0002、0 error） | `chrome_ui_smoke.log`、`chrome_calibration_ui.log` |
| 原始只读 SHA | `shasum -a 256` 用户两份 GLB、mannequin 夹具、资源底账 | `textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，与批次 5 记录一致（未变化） | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | 见证据目录 `git_diff_check.log`、`docs_links.log` | `git_diff_check.log`、`docs_links.log` |

**状态**：R11-B5-03 已由监督独立复验通过并关闭；R11-B5-01、R11-B5-02 仍为**整改中 / 待监督独立复验**；批次 5 不关闭、暂不进入批次 6。等待监督方基于新冻结快照独立复验。

## 第十一轮收尾批次 5 实跑结果（动作库多选闭环、装备握持/收剑切换、原地预览与双手约束；2027-01-01，R11-B5-01/R11-B5-02/R11-B5-03 仍为**整改中 / 待监督独立复验**；批次 4 已由监督独立复验正式关闭；批次 5 暂不关闭，暂不进入批次 6）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 新增回归红测（修复前） | 冻结 4.2 快照 `/private/tmp/was_round11_batch4_2_audit_20270101_200822` APFS 临时副本 + 当前 `test_round11_batch5.py`（未改快照/`.supervision/`） | **Ran 2 tests in 6.257s — FAILED (failures=2)**：`elbow_test` 缺 `data_grade`（`None != 'basic_placeholder'`）；equip 后手写 timeline 事件变 `manifest_default` 而非 `stored` | `red_4_2_new_tests.log` |
| R11-B5 定向回归与 P6 draw_weapon | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest -v apps.warfire_asset_studio.backend.tests.test_round11_batch5 apps.warfire_asset_studio.backend.tests.test_p6_remediation.P6RemediationTests.test_draw_weapon_parent_switch_is_baked_and_reimported`（真实 Blender 5.3.1 + Godot 4.8） | **Ran 3 tests in 36.115s — OK**（质量元数据/双手边界/前置；多选动作+手工片段+手写事件+draw_weapon 候选/正式发布+Godot 握点/切换+缓存；P6 draw_weapon 重导入） | `targeted_new_tests_and_p6.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 295 tests in 751.118s — OK（0 failure/error/skipped）**（既有 293 项全部保留 + 2 项 R11-B5 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed，built in 1.19s** | `full_tests.log` |
| 真实 Mac 批次 5 探针 | `apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch5_real_probe.py --output docs/warfire_asset_studio/evidence/round11_batch5/real_probe.json` | **`ROUND11_BATCH5_REAL_PROBE_OK`**：baseline 12 动作 + 0.72 均匀缩放副本（仅尺度验证）全链；帧对齐握点漂移 ≤1.81e-6 m；draw_weapon 13/13 帧烘焙误差 1.79e-7、切换前漂移 4.93e-7 m、结束后 hand.R 脱离 1.7467 m、`switch_continuity_ok=true`；候选预览不发布、正式 v0005；two_handed 409 `two_handed_constraint_unsupported` | `real_probe.log`、`real_probe.json` |
| 真实 Chrome 新 UI | `WAS_R11_B5_SCREEN_DIR=.../round11_batch5/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch5_animation_ui.py` | **`ROUND11_BATCH5_ANIMATION_UI_OK`**：多选 5 动作→单独试播 elbow_test 且选中保持 5→v0004→关闭重开 7 片段齐全；`manual_wave`/`elbow_test` 手写事件保留；Godot 轨道/循环/事件/握点/收剑指标断言通过；原地预览关闭根水平位移 1.000000m/开启 0.000000m、非根旋转 60.1852° 保持、关闭恢复 1.000000m、源 SHA/版本/job 不变；双手约束禁用+直接原因；480×849/浅色、0 browser error | `chrome_animation_ui.log`、`screenshots/was_round11_batch5_*.png` |
| 真实 Mac 普通资产回归 | `round11_batch2_recovery_probe.py --output .../real_recovery_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**（六行/换剑/补盾重试/取消/中断重启/损坏缓存/换版全部通过） | `real_recovery_probe.log`、`real_recovery_probe.json` |
| 既有 Chrome 回归 | `ui_smoke.py`、`round11_batch2_precondition_ui.py`、`round11_batch4_calibration_ui.py` | **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；**`ROUND11_BATCH2_PRECONDITION_UI_OK`**；**`ROUND11_BATCH4_CALIBRATION_UI_OK`**（v2 pre-bind manifest、1440×849/480×849/浅色、0 error） | `existing_chrome_ui_smoke.log`、`existing_chrome_precondition.log`、`existing_chrome_calibration.log` |
| 逐动作质量/局限表 | `action_quality_table.{md,csv,json}`（由 `templates.json` + `real_probe.json` 生成） | 12 个标准人形动作全部 `basic_placeholder`；含握点/脚滑/循环/事件/装备/局限/帧对齐与 60Hz 插值握点漂移；脚滑硬阈值 `null`；60Hz 插值漂移 ranged_attack≈0.308m/build≈0.169m/attack≈0.075m 等明确为占位质量局限；0.72 副本仅尺度验证 | `action_quality_table.md`、`.csv`、`.json` |
| 原始只读 SHA | `shasum -a 256` 用户两份 GLB、mannequin 夹具、资源底账并与 4.2 记录 diff | `textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，`SHA_UNCHANGED_OK` | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | 见证据目录 `git_diff_check.log`、`docs_links.log`（最终 `DIFF_CHECK_OK`；`DOC_LINKS_OK`） | `git_diff_check.log`、`docs_links.log` |

## 历史第十一轮收尾批次 4.2 实跑结果（已落库旧草稿的未确认升级绕过；监督复验通过并关闭，批次 4 正式关闭；2027-01-01）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 监督原探针：修复前 4.1 快照 | 临时目录复制 `legacy_draft_probe.py`；`WAS_DRAFT_PROBE_PHASE=seed` 用冻结 4.0 快照 `/private/tmp/was_round11_batch4_audit_20270101_170653` 创建真实旧草稿；同一临时 workspace 用冻结 4.1 快照 `/private/tmp/was_round11_batch4_1_audit_20270101_192239` `consume` | 4.0 落库 `user_confirmed=0 / views_reviewed=[] / assessment.status=ready / assessment.user_confirmed=false / assessment.can_bind=true / rule_version=rig-prebind-gate-v1`；4.1 `operation_precondition={ok:true, code:ready}`、`POST /api/jobs` **200**、`jobs_before=0 → jobs_after_post=1`、最终 job failed `prebind_confirmation_required`；`latest=v0001`、versions 仅 v0001 | `legacy_probe_4_1_red.json`、`legacy_probe_4_1_red_consume.log`、`legacy_probe_4_1_seed.log` |
| 监督原探针：当前工作树 | 同上 seed（新临时 workspace），`consume` 使用当前 worktree | `operation_precondition={ok:false, code:prebind_confirmation_required}`；`POST /api/jobs` **409**；headers `X-WAS-Precondition-Code: prebind_confirmation_required`、`X-WAS-Recovery-Route: /model/rigging`、`X-WAS-Recovery-Action: confirm_prebind_calibration`；`jobs_before=0 / jobs_after_post=0 / jobs_after=0`；`latest_before=latest_after=v0001`、versions 仅 `[v0001 imported]`；无 v0002/published pointer | `legacy_probe_current_green.json`、`legacy_probe_current_green_consume.log`、`legacy_probe_current_seed.log` |
| 新增升级回归红测（修复前） | 冻结 4.1 快照 APFS 临时副本 + 当前 `test_round11_batch4.py` 的 4 项新测试（未改快照/`.supervision/`） | **Ran 4 tests in 2.219s — FAILED (failures=1, errors=3)**：重试路径直接 `retry_precondition` 返回 `ok=true/code=ready`；其余因 4.1 缺少 v2 重算/`provenance_conflict`/`stored_assessment_rule_version`/`auto_accepted` 等新行为失败 | `red_4_1_new_tests.log` |
| R11-B4.2 定向回归 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest -v apps.warfire_asset_studio.backend.tests.test_round11_batch4`（真实 Blender 5.3.1 + Godot 4.8） | **Ran 15 tests in 43.981s — OK**（原 11 项全部保留 + 4 项新增：旧未确认两变体阻断与 PUT 恢复、6 类矛盾/缺失 provenance、旧已确认 v2 重验真实绑定 v0002 与缓存键、旧草稿重试门禁） | `targeted_round11_batch4.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 293 tests in 729.428s — OK（0 failure/error/skipped）**（既有 289 项全部保留 + 4 项 R11-B4.2 新回归）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed，built in 1.15s** | `full_tests.log` |
| 真实 Mac 批量/恢复探针 | `WAS_BLENDER_PATH=... WAS_GODOT_PATH=... apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch2_recovery_probe.py --output docs/warfire_asset_studio/evidence/round11_batch4_2/real_mac_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**（Blender 5.3.1 + Godot 4.8；`six_row_exclusion_template / huaxia_sword_only / maya_add_shield_retry / cancel_stage_boundary_retry / process_interrupt_restart / corrupt_cache_and_version_switch` 全部通过） | `real_mac_probe.log`、`real_mac_probe.json` |
| 真实 Chrome 校准/默认保存 UI | `WAS_R11_B4_SCREEN_DIR=.../round11_batch4_2/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch4_calibration_ui.py` | **`ROUND11_BATCH4_CALIBRATION_UI_OK`**：默认“保存绑定”先打开“待人工确认”遮罩、确认前无 job/v0002；确认后真实 v0001→v0002；manifest `pre_bind_calibration.rule_version=rig-prebind-gate-v2`、`status=confirmed`、`user_confirmed=true`、`auto_accepted=false`、`views_reviewed=[front,side]`、`manual_markers_changed=true`；1440×849 卡 1080×809、480×849 卡 464×833、浅色卡 `rgb(255,255,255)`、内部滚动且底部按钮可达、0 browser error；6 张截图 | `chrome_calibration_ui.log`、`screenshots/was_round11_batch4_*.png` |
| 既有 Chrome 回归 | `ui_smoke.py`、`round11_batch3_governance_ui.py`、`round11_batch2_precondition_ui.py` | **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；**`ROUND11_BATCH3_GOVERNANCE_UI_OK`**；**`ROUND11_BATCH2_PRECONDITION_UI_OK`** | `existing_chrome_ui_smoke.log`、`existing_chrome_governance.log`、`existing_chrome_precondition.log` |
| 原始只读 SHA | `shasum -a 256` 用户两份 GLB、mannequin 夹具、资源底账并与 4.1 记录 diff | `textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，`SHA_UNCHANGED_OK` | `original_sha256.txt` |
| 代码与文档卫生 | `git diff --check`；`python3 tools/check_docs_links.py` | `DIFF_CHECK_OK`；`DOC_LINKS_OK files=137 links=825 images=1` | `git_diff_check.log`、`docs_links.log` |

## 历史第十一轮收尾批次 4.1 实跑结果（无草稿门禁、真实 provenance、revision 并发；2027-01-01，R11-B4-02、R11-B4-03 仍为**整改中 / 待监督独立复验**；R11-B4-01 已由监督独立复验通过并关闭；批次 4 暂不关闭，暂不进入批次 5）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 监督原探针复跑（当前工作树） | `auto_bind_probe.py` | 单件无草稿 `single_post_status=409`，`latest=v0001`、versions 仅 `v0001/imported`、`draft_count=0`、无 job | `auto_bind_probe.log/.json` |
| 监督原探针复跑 | `batch_auto_probe.py` | batch row `state=blocked/reason_code=prebind_calibration_draft_required`、rig operation blocked；execute `409`；`jobs_after=[]`；`latest=v0001`；`drafts=0` | `batch_auto_probe.log/.json` |
| 监督原探针复跑 | `prebind_gate_probe.py` | 低把握 `single_job_post.status=409`；batch row blocked；`batch_execute.status=409`；`jobs_delta=0`；`latest_version=v0001` | `prebind_gate_probe.log/.json` |
| 监督原探针复跑 | `draft_provenance_probe.py` | draft `status=ready/can_bind=false/manual_confirmation_required=true/user_confirmed=false/auto_accepted=false/views_reviewed=[]`；`job_post_status=409`；`latest=v0001`；不伪造 confirmed | `draft_provenance_probe.log/.json` |
| 监督原探针复跑 | `revision_probe.py` | `missing_revision_accepted=false`（必须提供 revision）；探针后续 stale 分支因 `u` 未赋值自报 `name 'u' is not defined`；正式 stale/并发行为见下一定向回归 | `revision_probe.log/.json` |
| R11-B4.1 定向回归 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch4 -v`（真实 Blender 5.3.1 + Godot 4.8） | **Ran 11 tests in 41.162s — OK**：原 8 项 + 无草稿高/低把握单件/批量阻断 + 未确认 provenance + revision 缺省/过期/并发 | `targeted_round11_batch4.log` |
| 更高层既有回归适配 | `test_p1_e2e`、`test_p2_batch`（真实全链/失败恢复等）、`test_round5_binding`、`test_round9_anatomical_fit`、`test_round9_bone_edit`、`test_round10_rest_contract`、`test_round11_batch2/3` 定向复跑 | 全部保留并通过：既有正常绑定改为显式确认草稿；已有蒙皮复用/重绑、手工骨骼/动作/渲染无回退；真实低把握无草稿在前置阻断 | 对应定向日志与 `full_tests.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 289 tests in 923.759s — OK（0 failure/error/skipped）**；`vue-tsc` 通过；Vite **108 modules / 1.47s** | `full_tests.log` |
| 真实 Mac 普通资产探针 | `round11_batch2_recovery_probe.py --output .../real_mac_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**（Blender 5.3.1 + Godot 4.8；六行/换剑/补盾重试/取消/中断/损坏缓存/换版通过；普通资产不误伤） | `real_mac_probe.log/.json` |
| 真实 Chrome 校准/默认保存 UI | `tests/round11_batch4_calibration_ui.py`（WAS_R11_B4_SCREEN_DIR=evidence/.../screenshots） | **`ROUND11_BATCH4_CALIBRATION_UI_OK`**：默认“保存绑定”打开可审阅预览、初始草稿未确认且无 job/v0002；显示“待人工确认”；勾选确认前按钮禁用；确认后真实 v0001→v0002、manifest user_confirmed=true/auto_accepted=false/views_reviewed=[front,side]；1440×849/480×849/浅色、0 browser error | `chrome_calibration_ui.log`、`screenshots/was_round11_batch4_*.png` |
| 既有 Chrome 回归 | `round11_batch3_governance_ui.py`、`round11_batch2_precondition_ui.py`、`ui_smoke.py` | **ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK**；`UI_SMOKE_OK` 18 屏/0 error；`ui_smoke` 已按新政策在默认“保存绑定”后真实勾选确认 | `existing_chrome_*.log` |
| 原始只读 SHA | `shasum -a 256` 用户 GLB、mannequin 夹具、资源底账 | `31ba6714…efe8`、`22699fb8…1291`、`907763b8…e25a`、`465e5fb0…373e`、`aec0ef60…c82a` 前后一致 | `original_sha256.txt` |

**状态**：R11-B4-02、R11-B4-03 仍为**整改中 / 待监督独立复验**；R11-B4-01 已由监督独立复验通过并关闭；批次 4 暂不关闭，暂不进入批次 5。R11-B4-01 统计口径提醒：96 观测为 8 个样本行 × 12 个核心关节，包含 static/rig、texture/white 同源成对样本，**不是 96 个独立人体**；按 `same_source_group` 去重后的 P95 与报告总体不同（监督记录约 2.345%/7.061%），试行参考线仍为 `provisional_reference_not_a_gate`，`hard_gate_applied=false`。真实底账 9/7/2/0、9 验收类缺样阻塞、`delivery_ready=false` 保持；未调用收费 API/上传资产/安装 TRELLIS.2/实机 Blender 4.3.2；正式复杂美术人工验收/长时压测/Tauri 原生窗口逐按钮体验未做；ad-hoc 对外分发/公证暂缓。等待监督方基于新冻结快照独立复验，不自行关闭。

> 监督复验更新（2027-01-01）：R11-B4-01 已通过并关闭；R11-B4-02/03 转入批次 4.1，以下为历史批次 4 实跑记录。

## 第十一轮收尾批次 4 实跑结果（自动绑骨校准与低把握拦截；2027-01-01，R11-B4-01 / R11-B4-02 / R11-B4-03 均为**整改中 / 待监督独立复验**）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 新增测试实现前反证 | 将 `test_round11_batch4.py` 放入 `HEAD=1d0cc46` 临时快照运行 `unittest discover -p test_round11_batch4.py -v` | **FAILED (errors=1)**：新模块/接口不存在，`ImportError: cannot import name 'rig_calibration'` | `red_against_baseline_head.log` |
| R11-B4 定向后端回归（绿） | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch4 -v` | **Ran 8 tests in 22.129s — OK**：3 项评估单测 + 1 项基准 + 4 项 API/真实 Blender 测试 | `targeted_round11_batch4.log` |
| R11-B4-01 校准基准 | `WAS_BLENDER_PATH=... PYTHONPATH=... python -m warfire_asset_studio.rig_calibration_baseline --repo-root "$PWD" --output-dir docs/warfire_asset_studio/evidence/round11_batch4` | **`RIG_CALIBRATION_BASELINE_OK`**：9 样本、96 观测；median 2.256171% 身高（0.040905m）、P95 5.362349%（0.106556m）、worst 8.312811%（0.128871m）；试行线 `hard_gate_applied=false/approved=false/is_gate=false` | `rig_calibration_baseline.json`、`rig_calibration_joint_errors.csv`、`front_side_views/`（18 SVG）、`rig_calibration_baseline.log` |
| 正/负例真实绑定 | FastAPI TestClient + 真实 JobRunner，Blender 5.3.1 + Godot 4.8，workspace/GLB 临时副本 | 正例 `mannequin_static.glb` 确认手工肘标记后 `v0001→v0002`，rest record 实际坐标等于提交标记；左右颠倒 `left_right_conflict` 409、未确认 `prebind_confirmation_required` 409、取消 `prebind_calibration_cancelled` 409、几何选项过期 `preview_options_stale` 409、裸校准字段 `prebind_calibration_draft_required` 409、歧义 blob blocked；全部失败路径无新 job/版本/指针/成功缓存；源 SHA 不变 | 本次 `targeted_round11_batch4.log`；详情见 `README.md` |
| 真实 Chrome 校准 UI | `WAS_BLENDER_PATH=... WAS_GODOT_PATH=... WAS_R11_B4_SCREEN_DIR=docs/warfire_asset_studio/evidence/round11_batch4/screenshots PYTHONPATH=... python apps/warfire_asset_studio/tests/round11_batch4_calibration_ui.py` | **`ROUND11_BATCH4_CALIBRATION_UI_OK`**：真实预览轮廓+32 自动点+32 当前点+48 输入；正/背镜像持久化；交换左右阻断、撤销/重做、取消回预览；手工修改触发 `needs_confirmation` 与中文原因；未核对/未勾选禁用；确认后真实绑定 `v0002`；1440×849/480×849/浅色均无横向溢出并能滚动到底；0 browser error | `chrome_calibration_ui.log`、`screenshots/was_round11_batch4_*.png`（6 张） |
| 真实 Mac 普通资产探针 | `python apps/warfire_asset_studio/tests/round11_batch2_recovery_probe.py --output .../real_mac_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**：临时 workspace，Blender 5.3.1 + Godot 4.8，普通资产六行/换剑/补盾/取消/中断/损坏缓存/换版不误伤 | `real_mac_probe.log`、`real_mac_probe.json` |
| 既有 Chrome 回归 | `round11_batch3_governance_ui.py`、`round11_batch2_precondition_ui.py`、`ui_smoke.py` | **ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK**；18 屏、0 browser error；既有治理/前置/普通绑定流程未回退 | `existing_chrome_*.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 286 tests in 698.486s — OK（0 failure/error/skipped）**；`vue-tsc` 通过，Vite **108 modules / 1.16s** | `full_tests.log` |
| 原件只读 | `shasum -a 256` 原始用户 GLB、示例夹具与资源底账 | `textured_mesh.glb=31ba6714…efe8`、`white_mesh.glb=22699fb8…1291`、`mannequin_static.glb=907763b8…e25a`、`mannequin_rig.glb=465e5fb0…373e`、`test_asset_ledger.json=aec0ef60…c82a`；运行前后未变 | `original_sha256.txt` |

**状态**：R11-B4-01 / R11-B4-02 / R11-B4-03 均为**整改中 / 待监督独立复验**。批次 3 已由监督独立复验正式关闭（R11-B3-02 关闭；R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2 保持关闭）；缺样类别保持**缺样阻塞**，真实底账仍 9/7/2/0、9 验收类 blocked、`delivery_ready=false`。未调用收费 API、未上传资产、未安装 TRELLIS.2、未实机 Blender 4.3.2；试行参考线未获批准不是硬门禁；未做正式复杂美术人工验收、长时大批量压测、Tauri 原生窗口逐按钮人工体验；ad-hoc 对外分发/公证暂缓。等待监督方基于新冻结快照独立复验，不自行关闭。

> 监督结论更新（2027-01-01）：`R11-B3-02` 已通过独立复验并关闭，真实测试资产治理批次 3 正式关闭；以下批次 3.2 为历史实跑记录。

## 第十一轮收尾批次 3.2 实跑结果（真实绑定诊断证据链；2027-01-01，R11-B3-02 整改中 / 待监督独立复验，批次 3 不关闭）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 新增 4 项回归红测 | 在批次 3.1 冻结快照（`/private/tmp/was_round11_batch3_1_audit_20270101_131355`）上运行当前 `test_round11_batch3.py` 的 4 个新增测试 | **Ran 4 tests in 1.562s — FAILED (failures=2, errors=2)**：伪造 `diagnostic` 仍 HTTP 200/`coverage_ready`；`/governance/diagnose` 404；服务端字段缺失 | `red_new_regressions_against_batch3_1_snapshot.log` |
| 新增 4 项回归绿测 | 当前实现运行同一组 4 项 | **Ran 4 tests in 14.283s — OK**：伪造请求被忽略并 blocked；既有蒙皮/临时绑定真实 Blender 正例通过；11 类服务端诊断失配全部 blocked | `green_new_regressions.log` |
| 治理文件 23 项 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v`（WAS Blender/Godot 路径已设置） | **Ran 23 tests in 21.770s — OK** | `targeted_23_tests.log` |
| 监督绑定来源探针（红） | `.supervision/evidence/round11_batch3_1_review/binding_provenance_probe.py` 对旧快照运行 | 伪造 diagnostic 请求：**HTTP 200 / ok=true / `coverage_ready` / `coverage_eligible=true`** | `red_binding_provenance_snapshot.log`、`.json` |
| 监督绑定来源探针（绿） | 同一探针对当前工作树运行 | 同一伪造请求：**HTTP 200 / ok=false / `sample_diagnostic_missing` / `coverage_eligible=false`**；binding 为 `structural_only` + `server_verified=false` + `provenance=server_binding_diagnosis_required` | `binding_provenance_probe.log`、`.json` |
| 真实服务端绑定诊断探针 | `real_binding_diagnosis_probe.py`（临时 workspace；Blender 5.3.1 + Godot 4.8；运行 fastapi TestClient + 真实 JobRunner） | **`ROUND11_BATCH3_2_REAL_BINDING_DIAGNOSIS_OK`**：`mannequin_rig.glb` 既有蒙皮验证 → `binddiag_*`/`coverage_ready`/报告 SHA `243cb65c…`；`mannequin_static.glb` 临时真实绑定 → `binddiag_*`/`coverage_ready`/报告 SHA `eb519251…`；两例源 GLB SHA 前后不变、无版本/指针变化 | `real_binding_diagnosis_probe.{py,log,json}`、`real_binding_diagnosis_{skinned_mannequin,fresh_bind_mannequin}_report.json` |
| 其他监督探针复跑 | `version_action_probe`、`refresh_probe`、`logic_probe`、`delivery_purpose_probe`、`ui_gap_probe` | 全部通过：v2 版本/SHA 仍 blocked、刷新仍重置确认/授权、diagnostic_only 不计覆盖、`delivery_ready=false`、治理卡首屏可见且恢复表单 11 控件/0 browser error | `version_action_probe.*`、`refresh_probe.*`、`logic_probe.*`、`delivery_purpose_probe.*`、`ui_gap_probe.*` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 278 tests in 704.880s — OK（0 failure/error/skipped）**；`vue-tsc` 通过，Vite **108 modules / 1.54s** | `full_tests.log` |
| 真实 Mac 普通资产探针 | `round11_batch2_recovery_probe.py --output .../real_mac_probe.json` | **`ROUND11_BATCH2_REAL_PROBE_OK`**：六行/排除/换剑/补盾重试/取消/中断/损坏缓存/换版通过，普通资产不被治理误伤 | `real_mac_probe.log`、`.json` |
| 真实 Chrome 治理 UI（含绑定诊断） | `tests/round11_batch3_governance_ui.py`（真实 Blender 5.3.1 subprocess） | **`ROUND11_BATCH3_GOVERNANCE_UI_OK`**：绑定类表单未诊断时保存禁用；强制运行真实 Blender 诊断→通过→保存→`coverage_ready`；不可绑定静态样例真实诊断失败→错误可读/保存禁用/保持 blocked；既有 tagged/registered 恢复与取消/移除标签流程保留；0 browser error | `governance_ui.log`、`was_round11_batch3_ui_binding_diagnosed.png`、`was_round11_batch3_ui_governance_recovered.png`、`was_round11_batch3_ui_governance_registered_ready.png` |
| 旧前置 UI 回归 | `tests/round11_batch2_precondition_ui.py` | **`ROUND11_BATCH2_PRECONDITION_UI_OK`** | `batch2_ui_regression.log` |
| 全 UI 冒烟 | `tests/ui_smoke.py` | **`UI_SMOKE_OK`**：18 屏、`cards=6`、0 browser error | `ui_smoke.log` |
| 真实静态底账 | `python -m warfire_asset_studio.asset_governance --repo-root "$PWD" --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3_2` | **9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类 blocked / 3 诊断项保留 / `delivery_ready=false`**；运行前后资源 ledger SHA 均 `aec0ef60…` 未变 | `asset_ledger.json`、`coverage_matrix.json`、`raw_hashes.json`、`summary.json` |
| 原始 GLB 只读 | `shasum -a 256` 两份用户 GLB | `textured_mesh.glb=31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb=22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`（未变） | 本次命令输出 |

**状态**：批次 3.1 的 R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2 已由监督复验通过；**R11-B3-02 真实绑定诊断证据链仍为整改中 / 待监督独立复验，批次 3 不关闭**。缺样类别保持**缺样阻塞**；现有 9 份文件来源/授权 `missing`。未调用收费 API、未安装 TRELLIS.2、未实机 Blender 4.3.2、未对缺样类别冒充实机诊断、未做正式复杂美术/人工 GUI 逐项验收；方案 A 继续显式拒绝多组 `JOINTS_n/WEIGHTS_n`。等待监督方基于新冻结快照独立复验，不自行关闭。

## 第十一轮收尾批次 3.1 实跑结果（治理身份、刷新重新授权、用途/诊断策略与真实恢复入口；2027-01-01，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 批次 3.1 红测 | 实现前 `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v` | **Ran 17 tests in 5.650s — FAILED (failures=8)**：版本未绑定、刷新沿用旧确认、diagnostic_only 计入覆盖、binding 策略可降级、covered 行带 blockers 等先失败 | `red_before.log` |
| 批次 3.1 绿测 | 同一组修复后 | **Ran 17 tests in 6.285s — OK** | `green_after.log` |
| 新增边界红测（一） | `test_delivery_ready_requires_clean_diagnostic_rows` | 修复前 **FAIL**：诊断行仍有 `sample_source_missing` 时 `delivery_ready=true` | `delivery_ready_diag_red.log` |
| 新增边界绿测（一） | 收紧 `_summary` 后 | **OK**：脏诊断行 `delivery_ready=false`；补齐来源/授权后为 `true` | `delivery_ready_diag_green.log` |
| 新增边界红测（二） | `test_diagnostic_only_registration_binds_exact_version_and_content` | 修复前 **FAIL**：v0002 请求仍返回 `diagnostic_only`，复用 v0001 登记/诊断 | `diagnostic_only_version_red.log` |
| 新增边界绿测（二） | 为 `diagnostic_only` 增加同一版本/SHA 校验后 | **OK**：v0002 返回 `sample_version_mismatch`、`gate_applies=false`、`diagnostic_eligible=false`；v0001 按绑定仍可匹配；重登记 v0002 后恢复 | `diagnostic_only_version_green.log` |
| 治理定向 19 项 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v` | **Ran 19 tests in 6.977s — OK** | `targeted_19_tests.log` |
| 完整回归 | `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR，Blender 5.3.1 + Godot 4.8） | **Ran 274 tests in 653.801s — OK（0 failure/error/skipped）**；`vue-tsc` 通过、Vite **108 modules / 1.12s** | `full_tests.log` |
| 监督版本探针 | `.supervision/evidence/round11_batch3_review/version_action_probe.py`（只读，临时 workspace） | v0002 gate `ok=false/code=sample_version_mismatch`；batch execute 409；`jobs_after_execute=[]` | `version_action_probe.log`、`.json` |
| 监督刷新探针 | `.supervision/evidence/round11_batch3_review/refresh_probe.py` | `before_eligible=true` → 篡改后 `false` → refresh 后 `false`；`category_status=unconfirmed`、source/authorization `missing`、SHA changed `true` | `refresh_probe.log`、`.json` |
| 监督逻辑探针 | `.supervision/evidence/round11_batch3_review/logic_probe.py` | diagnostic_only：`status=diagnostic_only/ok=true/coverage=false`，acceptance 行 blocked；farmer 强制 `binding_required`、binding `structural_only`、`sample_diagnostic_missing` | `logic_probe.log`、`.json` |
| 监督用途探针 | `.supervision/evidence/round11_batch3_review/delivery_purpose_probe.py` | 9 个 diagnostic_only 登记：`delivery_ready=false`、`eligible_records=0`、`acceptance_covered=0/9` | `delivery_purpose_probe.log`、`.json` |
| 监督 UI 缺口探针 | `.supervision/evidence/round11_batch3_review/ui_gap_probe.py "$PWD"`（1440×849 Chrome，页内高 762） | 治理卡 `top=178.125 / bottom=379.297 / visible=true`；tagged/registered 点击主按钮后 `editableControlsInCard=11`；`browser_errors=[]` | `ui_gap_probe.log`、`.json`、`ui_gap_tagged_blocked.png`、`ui_gap_registered_blocked.png` |
| 真实 Mac 普通资产探针 | `round11_batch2_recovery_probe.py --output .../real_mac_probe.json`（Blender 5.3.1 + Godot 4.8，临时 workspace） | **`ROUND11_BATCH2_REAL_PROBE_OK`**：六行 6/5/1、排除保持、华夏换剑只改该行、玛雅补盾重试 attempt 2、取消/中断/损坏缓存/换版均无重复发布；普通未登记资产不误伤 | `real_mac_probe.log`、`.json` |
| 真实 Chrome 治理 UI | `tests/round11_batch3_governance_ui.py` | **`ROUND11_BATCH3_GOVERNANCE_UI_OK`**：真实登记→`coverage_ready`→取消登记仍 blocked→移除 tag→`ordinary`；registered 补授权→`coverage_ready`→取消→`ordinary`；0 browser error | `governance_ui.log`、`was_round11_batch3_ui_governance_recovered.png`、`was_round11_batch3_ui_governance_registered_ready.png` |
| 旧前置 UI 回归 | `tests/round11_batch2_precondition_ui.py` | **`ROUND11_BATCH2_PRECONDITION_UI_OK`** | `batch2_ui_regression.log` |
| 全 UI 冒烟 | `tests/ui_smoke.py` | **`UI_SMOKE_OK`**：18 屏、`cards=6`、0 browser error | `ui_smoke.log` |
| 真实底账 | `python -m warfire_asset_studio.asset_governance --repo-root "$PWD" --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3_1` | **9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类 blocked / 3 诊断项保留 / `delivery_ready=false`**；所有 9 份文件来源/授权 `missing`；不修改原始 GLB 或资源底账（运行前后 SHA 相同） | `asset_ledger.json`、`coverage_matrix.json`、`raw_hashes.json`、`summary.json` |
| 原始 GLB 只读 | `shasum -a 256` 两份用户 GLB | `textured_mesh.glb=31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb=22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`（未变） | 本次命令输出 |

**状态**：R11-B3-01/R11-B3-02/R11-B3-03 均为**整改中 / 待监督独立复验**；独立建筑、独立战象躯干、象鼻控制、无骑手战马、战车、剑、盾、剑鞘、宽衣农民均为**缺样阻塞**；现有 9 份文件来源/授权 `missing`。未调用收费 API、未安装 TRELLIS.2、未实机 Blender 4.3.2、未对缺失类别冒充实机诊断、未做正式复杂美术/人工 GUI 逐项验收；方案 A 继续显式拒绝任意多组 `JOINTS_n/WEIGHTS_n`。等待监督方基于新冻结快照独立复验，不自行关闭。

## 第十一轮收尾批次 3 实跑结果（真实测试资产治理；2027-01-01，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 真实底账 | `python -m warfire_asset_studio.asset_governance --repo-root "$PWD" --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json --write-ledger --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3` | **9 路径 / 7 唯一 SHA / 2 对重复（建筑×战象）**；`eligible_records=0`、验收覆盖 `0/9`、3 个诊断项保留（剑盾兵2/士兵2/Meshy52骨1）、`delivery_ready=false`；9 份文件来源/授权均 `missing`，全部 `sample_source_missing`+`sample_authorization_missing`；不修改原始 GLB | `asset_ledger.json`、`coverage_matrix.json`、`raw_hashes.json`、`summary.json` |
| 红测 | 实现前当前工作树运行 `python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v` | **Ran 9 tests in 0.620s — FAILED (failures=3, errors=6)**：治理模块不存在、治理 API 404；`red_before.log` | `red_before.log` |
| 绿测 | 实现后同一组 | **Ran 9 tests in 5.355s — OK**：真实9/7/2、重复/硬/软链接、篡改失效、缺样/来源授权/诊断缺失/失败、正例唯一授权可计入、API/预检/批量拒绝无副作用、普通资产不阻断、登记正例可规划 | `green_after.log` |
| 定向兼容 | `test_p2_batch + test_round11_batch2 + test_round11_batch3` | **Ran 29 tests in 67.919s — OK**（既有 P2/批次2真实路径无回退） | 本次命令输出 |
| 完整回归 | `WAS_BLENDER_PATH=... WAS_GODOT_PATH=... apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 264 tests in 657.278s — OK（0 failure/error/skipped）**；`vue-tsc` 通过、Vite build **108 modules / 1.07s** | `full_tests.log` |
| 真实 Mac 普通资产探针 | `round11_batch2_recovery_probe.py --output /tmp/was_r11_b3_real_probe.json`（临时 workspace；Blender 5.3.1 + Godot 4.8） | **`ROUND11_BATCH2_REAL_PROBE_OK`**：未登记/未加覆盖标签的普通资产仍正常批量、装备、动作、恢复、缓存与换版；证明治理门禁未误伤普通导入 | `real_mac_probe.log`、`real_mac_probe.json` |
| 真实 Chrome 治理 UI | `tests/round11_batch3_governance_ui.py`（临时 workspace/FastAPI/Vite/Chrome） | **`ROUND11_BATCH3_GOVERNANCE_UI_OK`**：覆盖样本治理卡显示“治理阻断”、来源缺失中文原因、唯一性/来源授权/诊断/缺样维度、底账 9/7/2、主按钮禁用、恢复入口刷新；普通资产显示“普通编辑资产”且不阻断 | `governance_ui.log`、`was_round11_batch3_ui_governance_blocked.png`、`was_round11_batch3_ui_governance_ordinary.png` |
| 旧 Chrome 回归 | `tests/round11_batch2_precondition_ui.py` | **`ROUND11_BATCH2_PRECONDITION_UI_OK`**（既有前置/恢复入口无回退） | `batch2_ui_regression.log` |
| 原始 GLB 只读 | `shasum -a 256` 两份用户 GLB | `textured_mesh.glb=31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb=22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`（未变） | 本次命令输出 |

**状态**：R11-B3-01/R11-B3-02/R11-B3-03 均为**整改中 / 待监督独立复验**；独立建筑、独立战象躯干、象鼻控制、无骑手战马、战车、剑、盾、剑鞘、宽衣农民均为**缺样阻塞**；现有 9 份文件来源/授权待负责人补充确认。未调用收费 API、未安装 TRELLIS.2、未实机 Blender 4.3.2、未对缺失类别冒充实机诊断、未做正式复杂美术/人工 GUI 逐项验收。等待监督方基于新冻结快照独立复验，不自行关闭。

> 监督结论更新（2027-01-01）：批次 2/2.1、R11-B2-01、R11-B2-02 已由监督方独立复验通过/关闭；以下批次 2 记录保留为当轮历史。

## 第十一轮收尾批次 2 残余实跑结果（R11-B2-01 + R11-B2-02；2026-12-31，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 基线 HEAD 说明 | `git status --short --branch`、`git show -s --format=... 1d0cc46` | 实际分支 `was-final-audit-batch0`（与本地 `main`）在 `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；父 `6c4cbbe`；`8597122` 为祖先；未 reset/amend/commit/push | 本次命令输出 |
| R11-B2-01/02 红测 | 当前新增测试文件复制到临时 HEAD 快照 `/tmp/was_r11_b2_red_audit`，运行 `unittest discover -s tests -p test_round11_batch2.py -v` | **Ran 12 tests in 7.213s — FAILED (failures=10)**：busy gate 未阻断，模板/动作/装备/外部依赖指纹未变化，`config_hash` 变化未清空 checkpoint（`/tmp/was_r11_b2_red_tests.log`） | `/tmp/was_r11_b2_red_tests.log` |
| R11-B2-01/02 绿测 | 当前工作树 `python -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch2 -v` | **Ran 12 tests in 7.878s — OK**（模板内容/版本、动作内容/版本、装备定义/socket/grip、外部依赖、依赖不变、config_hash 兜底、busy queued/running/API/different-version） | 本次命令输出 |
| P2 + R11 定向 | `python -m unittest test_p2_batch test_round11_batch2 -v` | **Ran 20 tests in 63.298s — OK**（真实 Blender/Godot P2 批量路径未回退） | 本次命令输出 |
| 完整回归 | Mac 默认 TMPDIR：`WAS_BLENDER_PATH=... WAS_GODOT_PATH=...; apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 255 tests in 696.342s — OK（0 FAIL/ERROR/skipped）**；`vue-tsc --noEmit` 通过，Vite build **108 modules / 1.53s**（既有 >500kB chunk warning） | `/tmp/was_r11_b2_full_tests.log` |
| 真实 Mac 批量恢复探针 | `round11_batch2_recovery_probe.py --output /tmp/was_r11_b2_real_probe.json`（Blender 5.3.1 + Godot 4.8，临时 workspace/临时 GLB） | **`ROUND11_BATCH2_REAL_PROBE_OK`**：六行 initial 5 selected/1 excluded/3 ready/2 pending，排除罗马后 2 ready，换模板仍排除；华夏换剑仅该行 v0002 equip + v0003 actions，`elbow_test`/`idle` 两段 Godot 形变通过且其他行不变；玛雅补盾重试 attempt 2、仅 1 个 equip 版本；取消/重启中断重试不重复发布；损坏缓存 `cache_hit=false` 发布 v0003；旧快照 `source_version_superseded` 409 | `/tmp/was_r11_b2_real_probe.log`、`/tmp/was_r11_b2_real_probe.json` |
| 真实 Chrome 前置/恢复 UI | `tests/round11_batch2_precondition_ui.py`（1440×849，真实 FastAPI+Vite+Chrome） | **`ROUND11_BATCH2_PRECONDITION_UI_OK`**：Rigging/Equipment/Animation/Batch/Tasks 无效主按钮禁用并显示服务端原因/恢复入口；新增同版本 busy 场景显示“等待当前任务完成或刷新后重试”，点击后真实刷新任务状态（toast 出现），0 browser error | `/tmp/was_r11_b2_precondition_ui.log`、`/tmp/was_round11_batch2_ui_busy_refresh.png` |
| 用户原 GLB 只读核验 | `shasum -a 256` | `textured_mesh.glb` = `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb` = `22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`（与冻结值一致，测试均在临时副本） | 本次命令输出 |

**状态**：R11-B2-01（stage fingerprint 依赖版本/内容）与 R11-B2-02（retry 同资产版本 busy 门禁）均为**整改中/待监督独立复验**；R10-18-R1、R10-19 已按监督方结论关闭，R10-02/03/11/13/17 保持关闭。未验证：Blender 4.3.2 实机、收费 API/外部 Provider 权重、长时大批量压测、正式复杂美术/人工 GUI 逐项体验、对外分发 Developer ID/公证。等待监督方基于新冻结快照独立复验，不自行关闭。

## 第十一轮收尾批次 2 实跑结果（2026-12-31，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 批次 2 红测 | 批次 2 新回归在冻结批次 1 快照 `/private/tmp/was_round11_batch1_audit_20261231_094845` 的临时副本上运行 | **Ran 6 tests in 1.495s — FAILED (failures=1, errors=5)**：API 无 `preconditions`，无统一 `operation_precondition`/`precondition_bundle`/`retry_precondition`，检查点过滤失败 | `/tmp/was_round11_batch2_red.log` |
| 批次 2 绿测 | 当前工作树同一组回归 | **Ran 6 tests in 5.785s — OK（0 skipped）** | `/tmp/was_round11_batch2_green.log` |
| 完整回归 | `export WAS_BLENDER_PATH=... WAS_GODOT_PATH=...; apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 249 tests in 684.759s — OK（0 FAIL/ERROR/skipped）**；`vue-tsc --noEmit` 通过，Vite **108 modules / 1.14s** | `/tmp/was_round11_batch2_full.log` |
| 真实 Mac 批量恢复探针 | `tests/round11_batch2_recovery_probe.py --output /tmp/was_round11_batch2_real_probe.json`（Blender 5.3.1 + Godot 4.8；临时 workspace/临时 GLB 副本） | **`ROUND11_BATCH2_REAL_PROBE_OK`**：六行 5/1、罗马排除后 ready 3→2 且换模板仍排除；华夏换剑仅该行 v0002/v0003、保留 `elbow_test`+`idle`、其余行/指针不变；玛雅受控失败后补盾重试 attempt 2、仅 1 个 equip 版本；取消/中断重启可续跑且不重复发布；损坏缓存 `cache_hit=false` 发布 v0003；旧快照 `source_version_superseded` 409 | `/tmp/was_round11_batch2_real_probe.json`、`/tmp/was_round11_batch2_real_probe.log` |
| 真实 Chrome 前置状态 | `tests/round11_batch2_precondition_ui.py` | **`ROUND11_BATCH2_PRECONDITION_UI_OK`**：Rigging/Equipment/Animation/Batch/Tasks 主按钮在无效状态禁用并显示服务端原因/恢复入口；恢复点击到达 `/model/rigging`；主恢复按钮几何在 1440×849 视口内 | `/tmp/was_round11_batch2_precondition_ui.log`、`/tmp/was_round11_batch2_ui_*.png` |
| 完整 Chrome UI 冒烟 | `tests/ui_smoke.py` | **`UI_SMOKE_OK`**：18 屏、6 cards、browser_errors=[] | `/tmp/was_round11_batch2_ui_smoke.log`、`build/warfire_asset_studio_ui/screens/` |
| 前端单独门禁 | `npm --prefix apps/warfire_asset_studio/frontend run typecheck && npm ... run build` | `vue-tsc --noEmit` 通过；Vite build **108 modules transformed / 1.10–1.14s**（仅既有 >500kB chunk 警告） | 本次命令输出 |
| 文档/口径 | `apps/warfire_asset_studio/README.md` 当前边界、`.development/TEST_RESULTS.md` 安装副本摘要 | README 已写 R10-02/03/11/13/17/18-R1/19 监督关闭、批次 2 待复验；安装副本规范摘要与旧安装探针 `adefe8...` 算法口径已明确区分 | 本次差异；规范摘要 `d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177` |

**状态**：批次 2 全部项目仍为**整改中/待监督独立复验**；R10-18-R1、R10-19 按监督方独立复验结论为已关闭。未验证：Blender 4.3.2 实机、收费 API/外部 Provider 权重、长时大批量压测、正式复杂美术/人工 GUI 逐项体验、对外分发 Developer ID/公证；等待监督方重新冻结快照后独立复验。

> 历史口径说明：以下“第十一轮收尾批次 1”记录为当轮开发自测状态；R10-18-R1、R10-19 后续已由监督方独立复验通过/关闭，历史行保留不删改。

## 第十一轮收尾批次 1 实跑结果（R10-18-R1 + R10-19；2026-12-30，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| R10-18-R1 红测 | 新增同 armature 2-skin metadata-free（相同/子集）与 API 候选回归 | **Ran 2 tests in 1.900s — FAILED (failures=3)**：相同/子集均 `terminal_multi_skin_assembly=true`，API 候选路径被前置拒绝 | `/tmp/was_round11_batch1_red_r10_18.log` |
| R10-18-R1 绿测 | 同两项修复后回归 | **Ran 2 tests in 14.484s — OK**：infer 成功、候选 `estimated=true/pending`、latest 仍 v0001、确认后可派生；真多 armature 仍终态拒绝 | `/tmp/was_round11_batch1_green_r10_18.log` |
| R10-18-R1 兼容定向 | R10-03 重名第二 skin、scaled multi-skin IBM、terminal 全派生入口 | **Ran 3 tests in 4.943s — OK**；真多 armature `rig/equip/actions/action/weight_edit/mesh_repair/bone_edit` 均无新版本/指针/缓存 | `/tmp/was_round11_batch1_targeted_r10_compat.log` |
| R10-19 红测 | 共享命令/调用点/10 adapter AST/真实 Blender 探针 | **Ran 6 tests in 0.697s — FAILED (failures=11, errors=3)**：`--python-expr` 缺失、4 个调用点未统一、10 个 adapter 无顶部防护；真实 Blender 探针证明 `--python-expr` 机制本身有效 | `/tmp/was_round11_batch1_red_r10_19.log` |
| R10-19 绿测 | 修复后同一组回归 | **Ran 6 tests in 1.084s — OK**；真实 Blender 5.3.1 `WAS_BLENDER_NO_BYTECODE_OK`，本地 import 0 个 `__pycache__`/`.pyc` | `/tmp/was_round11_batch1_green_r10_19.log` |
| 完整回归 | `export WAS_BLENDER_PATH=... WAS_GODOT_PATH=...; apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR） | **Ran 243 tests in 700.115s — OK（0 skipped）**；`vue-tsc` 通过，Vite **108 modules / 1.12s**（批次 0/0.1 基线 235 + 本批新增 8） | `/tmp/was_round11_batch1_full.log` |
| 真实 Chrome | `tests/ui_smoke.py`（真实 Chrome headless + FastAPI/Blender/Godot） | **UI_SMOKE_OK**：18 屏、cards=6、0 browser error | `/tmp/was_round11_ui_smoke.log` |
| 真实 Blender/Godot 往返 | `tests/round10_rest_roundtrip_probe.py`（Blender 5.3.1 + Godot 4.8） | **ROUND10_REST_ROUNDTRIP_OK**：v0002→v0005，未动端点/共享间隙 0.0m，elbow_test+idle 全部形变通过 | `/tmp/was_round11_rest_roundtrip.log` |
| 旧安装包现状核对 | 隔离复制旧 `~/Applications`，核对 bundle 内 `.pyc` 与 strict codesign（未修改安装源） | 旧安装副本已有 3 个 `.pyc`（`__init__`/`rest_contract`/`rig_fit`），strict codesign 失败（`a sealed resource is missing or invalid`）；监督交接已确认干净 dist 单次 bind 会新增这 3 个 `.pyc`，本轮以自动红测和真实 Blender 探针锁定同一根因 | 本次隔离会话输出 |
| Release 构建 | `build_app.sh release`（含预发布与 dist 两轮 `package_verify --smoke`） | `WAS_BUNDLE_VERIFY_OK files=2406 macho=98 symlinks=0 sbom_packages=514 bytes=90773011`；`WAS_RELOCATED_BLENDER_BIND_OK files=2406 digest=d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177 pycache=0`；`WAS_RELOCATED_SMOKE_OK`；`WAS_APP_READY .../dist/Warfire Asset Studio.app`；92M | `/tmp/was_round11_batch1_build.log` |
| 安装副本真实任务 | 安装 release 到 `~/Applications/Warfire Asset Studio.app` 后，用安装副本 bundled runtime 执行真实 rig 任务（`mannequin_static.glb`，Blender 5.3.1 + Godot 4.8） | **INSTALLED_BIND_OK**：`v0002`、`reused_existing_rig=false`、`godot_ok=true`、`glb_exists=true`；任务前后 **2406 files / canonical package digest `d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177`（按 `package_verify` 规范算法，与 dist 一致；早期安装探针的 `adefe8cf...` 为旧算法/旧安装快照摘要，不作规范同步口径）/ pycache=0** 完全一致；strict codesign valid；`package_verify --smoke` 输出 `WAS_RELOCATED_BLENDER_BIND_OK ... pycache=0` + `WAS_RELOCATED_SMOKE_OK` | `/tmp/was_round11_installed_bind.log`、`/tmp/was_round11_install.log` |
| 源码/包同步 | `python3 apps/warfire_asset_studio/tests/package_source_sync.py` | **WAS_SOURCE_SYNC_OK files=35 release=35/35 installed=35/35**；`generation_sha256=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5` | 本次输出 |
| 用户 GLB 只读 | `shasum -a 256` 复核两份用户 GLB | `textured_mesh.glb` `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb` `22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291` | 本次输出 |

**状态**：R10-18-R1、R10-19 仍为**整改中/待监督独立复验**；不自行关闭。未验证：bundle 内 `bone_edit`/`extract_rest_record`/render 未另跑真实任务（bind 的 bundle smoke、全部 adapter 的顶部防护和命令构造有自动回归）；未实机 Blender 4.3.2、未调用收费 API/上传/TRELLIS.2/安装权重、未做长时压测/正式复杂美术人工验收、未做 Developer ID/公证。


## 第十轮最终复验（Final Audit）后续整改实跑结果（2026-12-29，整改中 / 待监督独立复验）

| 范围 | 命令 / 场景 | 实际结果 |
|---|---|---|
| 修复前定向红测（8 项） | `python -m unittest`：R10-03 同名第二 skin、R10-11 单类别迁移、R10-02/13 coordinate-only 恢复、R10-18 terminal fixture 派生、R10-17 README | **8 FAIL**：duplicate candidate 返回 `duplicate_errors=[]`/recover 非空；coordinate-only 返回 `estimated=false`；4 个单类别 guard 未拒绝；terminal 派生未报“终态”；README 含旧 195/98/90438150/33/33 与 R9 开放文案。日志 `/tmp/was_r10_final_red_tests.log` |
| 修复后定向绿测 | 7 个后端专项；R10 合同+便携 40 项 | 7/7 **Ran 7 tests in 27.286s — OK**（`/tmp/was_r10_final_green_targeted_clean.log`）；40/40 **Ran 40 tests in 95.846s — OK**（`/tmp/was_r10_final_contracts.log`） |
| R10-03 节点身份 | `duplicate_name_second_skin` stripped GLB（第二 skin 唯一 joint 名称 `hips`、node[20]） | 内嵌版本 `inspect_ok=false/status=invalid`；stripped 候选 `validate_rest_record_against_glb != []`（含 `candidate_record_duplicate_joint_node_name:hips:nodes[12,20]`），`recover_rest_record_from_bind_report is None`；rig 流水线在 Blender 前拒绝，无版本/指针/缓存 |
| R10-11 单类别 guard | Blender 5.3.1 `_signature_from_weights`/`_ensure_no_new_cross_limb_weights` 实际探针 | `arm_left→arm_right`、`arm_left→leg_left`、`custom_left→arm_right`、未分类→`arm_right` 全部拒绝；清理已有跨肢类别仍允许；20k 网格仅处理 57 顶点、失败注入原权重不变；既有 local/full 正例通过 |
| R10-02/R10-13 恢复边界 | stripped GLB + coordinate-only report；篡改 `hand.R.tail` +0.146714m；contract pending 检查 | 修复前 `estimated=false/provenance=bind_report_recovered`；修复后 `estimated=true/provenance=bind_report_unverified`、所有 `tail_source=bind_report_unverified`、`rest_confirmation_required=true/rest_confirmation_status=pending`；顶层 `estimated`/`rest_record_sha256` 矛盾仍拒绝；有效 embedded/authored exact 路径通过；`REST_RULE_VERSION=was-rest-skeleton-v5` |
| R10-18 终态边界 | 真实 horse/chariot/elephant compose 输出与 multi-skin terminal fixture；`rig/bone_edit/equip/actions/action/weight_edit/mesh_repair` | compose 结果 `terminal_output=true/derivation_allowed=false/rest_metadata_status=missing`，inspect `binding_mode=multi_skin/rest_metadata=missing/terminal_multi_skin_assembly=true`；所有派生入口在 Blender 前以“终态多骨架”拒绝（bone_edit API 409），无版本/指针/缓存；`MountsView` 显示终态提示且 `UI_SMOKE_OK` 验证 `data-terminal-boundary` |
| 完整全量回归 | `apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 231 tests in 708.045s — OK**（0 FAIL/ERROR/skipped）；`vue-tsc --noEmit` 通过，Vite build **103 modules / 3.49s**（`/tmp/was_r10_final_full.log`） |
| 真实 Blender/Godot | `round10_rest_roundtrip_probe.py`；Blender 5.3.1；Godot 4.8 | `ROUND10_REST_ROUNDTRIP_OK`：`v0002→v0003→v0004→v0005`，未动端点/共享间隙 `0.0m`，`actions_final=["elbow_test","idle"]`，Godot 两段形变均通过 |
| 真实 Chrome UI | `round10_skeleton_editing_ui.py`、`round10_pose_preview_ui.py`、`round10_legacy_confirm_ui.py`、`round10_thick_snap_ui.py`、`round9_bone_editor_ui.py`、`round9_settings_ui.py`、`ui_smoke.py` | 全部输出 `..._UI_OK`/`UI_SMOKE_OK`；`UI_SMOKE_OK` 18 屏、0 browser error；thick snap `overlap_ambiguous=true`、depth 4.506845 两次锁定，用户原件 SHA 31ba…efe8 未变；设置页 3 工具跨 4 尺寸/浅色正常 |
| 最终 Release/安装 | `build_app.sh release`；`install_app.sh "$HOME/Applications" --no-build`；codesign；双 `package_verify --smoke`；`package_source_sync`；`open -na` + `curl /api/health` | `WAS_BUNDLE_FINALIZED packages=514`、`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`、`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`、`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`；92M/85.46 MiB；dist+installed strict codesign valid；双 smoke OK；源码同步 **35/35**（self-test 4/4，`generation_sha256=402dd04d…d3888e5`）；App PID 87558 / backend PID 87579 / `127.0.0.1:53707`，`/api/health` ok=true |
| 用户 GLB 只读 | `shasum -a 256` 最终复核 | `textured_mesh.glb` = `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb` = `22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`，与冻结值一致 |

**状态**：R10-02、R10-03、R10-11、R10-13、R10-17、R10-18 仅“整改中/待监督独立复验”；R9-03/04/05 与 R10-01/04/05/06/07/08/09/10/12/14/15/16 保持已关闭；未 commit/push，未修改 `.supervision/`。未验证边界同 README/PACKAGING：未实机 Blender 4.3.2、方案 A 显式拒绝多组 JOINTS/WEIGHTS、未调用收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批、ad-hoc 仅本机内部、历史坏版本不自动清理。

## 第十轮独立复验（Re-audit）后续整改实跑结果（历史，上一轮；以顶部 Final Audit 为准）

| 范围 | 命令 / 场景 | 实际结果 |
|---|---|---|
| 修复前红测（专项） | `python -m unittest tests.test_round10_supervision_contract.Round10SupervisionContractTests.test_connection_specific_fields_inferred_provenance_and_actual_map_are_strict tests.test_round10_rest_contract.Round10RestRecordTests.test_recovery_rejects_unbound_reports_and_never_launders_estimated tests.test_round10_rest_contract.Round10RestRecordTests.test_inspector_rejects_partial_record_ibm_count_and_conflicting_records tests.test_round10_rest_contract.Round10RestPipelineTests.test_mesh_repair_gate_uses_actual_skin_and_allows_unskinned_nonse_static_kinds tests.test_round10_rest_contract.Round10CrossLimbGuardTests -v` | **5 FAIL**：connection fields、recovery 顶层矛盾、第二套 skin、静态 humanoid mesh_repair、cross-limb swap 均未按预期拒绝；随后修复后 5/5 PASS |
| 修复前/后 UI 红绿 | `round10_pose_preview_ui.py`；`round10_skeleton_editing_ui.py`；`round10_legacy_confirm_ui.py` | 修复前：root scale 0.5 `detached`、关闭编辑 `draftCount=18`、dirty confirm `disabled=False`；修复后：`ROUND10_POSE_PREVIEW_UI_OK`（root .5 `shared` gap .000075 / 2 `detached` gap .00012、z90/-z90/nested 重复镜像一致）、`ROUND10_SKELETON_EDITING_UI_OK`（关闭 draftCount=0，重开 subtree/policy/lock/undo/redo 复位）、`ROUND10_LEGACY_CONFIRM_UI_OK`（dirty disabled，重置后确认成功） |
| 复核追加 R10-13 红测 | stripped GLB + coordinate-only bind report 顶层 `estimated=true` / `null`；同方法另测 `rest_record_sha256` | 修复前 `estimated=true` 被忽略并返回 `estimated=false` 非空记录（红）；修复后两者均 `None`；三组合同专项 **36/36 OK（90.203s）** |
| 合同/回归专项 | `python -m unittest tests.test_round10_supervision_contract tests.test_round10_topology_contract tests.test_round10_rest_contract -v`；完整 `apps/warfire_asset_studio/scripts/run_tests.sh` | 专项：supervision **7/7**、topology **8/8**、rest **21/21**；完整：**Ran 231 tests in 661.590s — OK（0 skipped）**；前端 `vue-tsc` + Vite build **103 modules / 1.08s** |
| R10-03 全局 skin | 新增 `unrecorded_second_skin_variant`（18 骨 record + 独立 1 骨 skin）与 stripped-metadata 版本 | 有 metadata 变体 `inspect_ok=false`、`rest_metadata.status=invalid`、`record=None`、error 含 `skin_joints_not_covered_by_rest_record`；无 metadata 候选校验含 `candidate_record_skin_uncovered`；无 version/pointer/cache |
| R10-16 mesh_repair | 新增六种 kind 静态 GLB 回归 + legacy skinned 负例 | humanoid/unit/equipment/mount/vehicle/chariot 全部 `mesh_repair passed`（candidate，latest 不变）；MANNEQUIN_RIG 有 skin 无 v2 仍前置 failed、仅 v0001 |
| R10-11 local/跨肢 | `Round10CrossLimbGuardTests`；20k 顶点大网格失败注入；wrapped preserve/local/full | `local_vertex_envelope`：`mesh_clone_created=False/full_mesh_recompute=False/processed_vertices=57`（20k 网格 <5s）；equal-count swap/left-right swap/arm→leg 均抛 `新增跨肢串权顶点`；注入失败后原 vertex groups 完全不变；锁定区/未授权变更 0；wrapped 三策略通过 |
| 真实 Blender/Godot 与其余 Chrome | `round10_rest_roundtrip_probe.py`；`round10_thick_snap_ui.py`；`round9_bone_editor_ui.py`；`round9_settings_ui.py`；`ui_smoke.py` | `ROUND10_REST_ROUNDTRIP_OK`（端点/共享间隙 0.0m、elbow_test+idle 两段全覆盖）；`ROUND10_THICK_SNAP_UI_OK`（ambiguous=true、depth 4.506845 两次锁定、用户 SHA 31ba…efe8）；`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`（18 screens/0 error）；用户 white_mesh SHA 2269…1291 未变 |
| 内部 Release 重建/安装 | `build_app.sh release`；`install_app.sh "$HOME/Applications" --no-build`；codesign；双 `package_verify --smoke`；`package_source_sync`；`open -na` + `curl /api/health` | `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.46 MiB/92M；dist+installed strict codesign valid；两份 smoke OK；35/35（self-test 4/4）；安装版 App PID 45483 / backend PID 45507 / 60660，`/api/health` `ok=true,version=1.0.0-p1,paid_cloud_enabled=false` |

**状态**：R10-03、R10-07、R10-08、R10-09、R10-11、R10-13、R10-16 均为**整改中/待监督独立复验**；R10-01/04/05/06/10/12/14/15 与 R9-03/04/05 保持监督已关闭；未 commit/push，未改 `.supervision/`。未验证边界同 FIX_LOG：未实机 Blender 4.3.2、方案 A 拒绝多组 JOINTS/WEIGHTS、未做收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批、ad-hoc 仅本机内部使用。

## 第十轮独立复验整改最终实跑结果（2026-12-29，开发自测，R10-01～R10-15 整改中 / 待监督独立复验）

> 冻结基线 `0650168ec7d67363661fcc8e84f75b1beb7ce8f8`；监督证据只读：`.supervision/ROUND10_{REPORT,ISSUES}.md`、`HANDOFF_ROUND10.md`、`TEST_MATRIX_ROUND10.csv`、`evidence/round10/independent_probe_summary.json`。上述证据中的原始失败值只用作红测基线；以下均为本工作树最终复跑。未改 `.supervision/`、未 commit/push、未调用收费 API、未安装 TRELLIS.2；用户 GLB 始终在临时副本测，原件 SHA 未变。

| 验收项 | 命令/场景 | 最终实际结果 |
|---|---|---|
| 原红测基线与变更 | 监督独立探针记录（不修改）+ `test_round10_rest_contract` 新负例 | 原证据：estimated 翻转签名不变、1/18 骨/IBM count=0 ok、0.5mm 偏移通过、legacy weight_edit 发布无 rest、IK 不等长长度误差 0.3074176m、mirror axis 0→0.05、214 全量 1 fail/8 skipped；现对应负例/真实流程均由以下绿测覆盖（见 FIX_LOG R10-01～R10-15） |
| 后端合同/拓扑 | `python -m unittest tests.test_round10_supervision_contract tests.test_round10_topology_contract`；`tests.test_round10_rest_contract`（全量） | **supervision 6/6 OK；topology 8/8 OK；rest 19/19 OK**（含跨肢 guard、wrapped 父节点 preserve/local/full、多 skin/IBM、0.05/0.15/0.5mm 边界、partial/IBM 0/17/19/duplicate/NaN/row4/inconsistent/冲突 v2/mixed、估算恢复、旧缓存/模板 key、legacy 五派生前置拒绝） |
| 旧回归迁移与真实链 | `tests.test_p1_e2e tests.test_p2_batch tests.test_p3_render tests.test_p6_remediation tests.test_round2_core tests.test_round8_actions_preserve tests.test_round5_mounts tests.test_p5_mounts`（全量套件逐项） | 全部 OK；`test_p5_mounts` 11/11；P2 preview/formal/height、P3 96 帧渲染、P6 破洞/减面/权重/draw_weapon、Round2 外部装备依赖、R8 多片段保留均通过；legacy 测试已先完成真实 rig+人工确认再测派生 |
| 完整后端+前端 | `apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 228 tests in 600.813s — OK（0 FAIL/ERROR/skipped）**；run_tests 对 `skipped=[1-9]` 直接非零失败；随后 `vue-tsc --noEmit` PASS、Vite build **103 modules / built in 1.05s**（仅既有 >500kB chunk 警告） |
| 真实 Blender 5.3.1 / Godot 4.8 正例 | `PYTHONPATH=... round10_rest_roundtrip_probe.py`；`test_round5_binding`/`test_round9_anatomical_fit`/`test_round9_bone_edit`/`test_round5_integrity` | `ROUND10_REST_ROUNDTRIP_OK`：bent_elbow 初绑 v0002→+10mm v0003→+12mm v0004→idle v0005，未动端点最大漂移 **0.0m**、共享分叉最大间隙 **0.0m**，`actions=[elbow_test,idle]` Godot 两段均通过；textured_mesh/white_mesh 绑定/形变/原件 SHA 不变；Blender 5.3.1/Godot 4.8 固定基线 |
| 真实 Chrome 拓扑/姿态/吸附 | `round10_skeleton_editing_ui.py`；`round10_pose_preview_ui.py`；`round10_thick_snap_ui.py` | `ROUND10_SKELETON_EDITING_UI_OK`（共享颈/骨盆/双髋/子树/镜像、两次撤销、Esc/pointercancel、dirty guard、policy reset、X-ray 开/关遮挡、姿态 brush disabled）；`ROUND10_POSE_PREVIEW_UI_OK`（unequal `ok=true,lengthError=0,lowerLength=3`，near/far 夹紧保长，NaN/Inf invalid，legacy_topology_scales `0.01,0.1,1,10` 与后端连接/offset 一致，480×800 无横向溢出）；`ROUND10_THICK_SNAP_UI_OK`（`textured_mesh` 临时副本 thickness=0.208941，candidates=3，**overlap_ambiguous=true**，两次采样 depth=4.506845→4.506845 锁定，原件 SHA `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8` 不变） |
| 真实 Chrome 其余 UI | `round10_legacy_confirm_ui.py`；`round9_bone_editor_ui.py`；`round9_settings_ui.py`；`ui_smoke.py` | `ROUND10_LEGACY_CONFIRM_UI_OK`（candidate v0002/estimated，latest v0001→确认后 v0002）；`ROUND9_BONE_EDITOR_UI_OK`（尺度/标签/callout/底部不遮挡/480 浅色）；`ROUND9_SETTINGS_UI_OK`（3 项可选工具及 4 尺寸/浅色/滚动）；`UI_SMOKE_OK`（18 screen、0 browser error；含 P5 真实 mount compose、P6 action 保片段链） |
| 用户 GLB 只读 | `shasum -a 256` 前后 + 测试内断言 | `textured_mesh.glb`=`31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；`white_mesh.glb`=`22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`，前后一致 |
| Release 重建（提交后源码状态，未 commit） | `build_app.sh release` | 前端 build 1.06s；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90625921`；`WAS_RELOCATED_SMOKE_OK`；Tauri 85.45 MiB / 磁盘 92M；默认交付 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app` |
| 安装/签名/烟测 | `install_app.sh "$HOME/Applications" --no-build`；`codesign --verify --deep --strict --verbose=2`（dist+installed）；`package_verify.py --smoke`（两份） | 安装到 `~/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；两处严格 codesign 均 `valid on disk` + `satisfies its Designated Requirement`；两份 `package_verify` 均 `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 sbom_packages=514 bytes=90625921` + `WAS_RELOCATED_SMOKE_OK` |
| 源码/包同步 | `package_source_sync.py --self-test` + 三方 JSON 比对 | 自测 **4/4**；`files=35`，release **35/35**、installed **35/35**，missing/extra/mismatch 均空；`generation_sha256=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5` |
| 清理/新安装启动 | `package_cleanup.py --installed` → kill old dist Tauri PID 16565 → `--verify-none`；`open -na "$HOME/Applications/Warfire Asset Studio.app"`；`curl /api/health` | 旧残留 backend 1 个已终止（`found=1 terminated=1 residual=0`），旧 dist App PID 16565 已完全退出后重建；新 App PID 69458 / 内嵌 backend PID 69482 / `127.0.0.1:62478`，`GET /api/health` = `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}` |
| 未验证/保留边界 | 不宣称 | R10-01～R10-15 与 R9-03/04/05 均待监督独立复验；未实机 Blender 4.3.2（R8-03/04 仅审计并由矩阵阻断）；方案 A 显式拒绝任何 n≥1 多组 JOINTS/WEIGHTS；未做收费 API/上传/TRELLIS.2/长时批量压测/正式复杂美术人工审批；ad-hoc 仅内部，未做 Developer ID/公证；历史坏版本不自动清理；未 commit/push，`.supervision/` 未修改 |

> 以下 214 项为第十轮中间自测历史记录，已被上方 228 项最终结果取代。

## 第十轮监督整改实跑结果（2026-12-29，开发自测，整改中 / 待复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 红测（修复前） | `tests.test_round10_rest_contract.Round10RestRecordTests.test_missing_metadata_recovers_from_matching_bind_report_or_editable_blend`；`Round10RestPipelineTests.test_legacy_missing_rest_metadata_is_candidate_and_requires_confirmation`；基线 `0650168` 临时 worktree 复制新合同测试 | 修复前前者 `ERROR`（缺少 `recover_rest_record_from_bind_report`），后者 `FAIL`（`candidate=False`，估算 GLB 被静默发布）；基线 `0650168` 新测试 `ModuleNotFoundError: warfire_asset_studio.rest_contract`（说明旧实现没有统一合同） | 本轮命令输出；临时 worktree 日志 `/tmp/was_r10_baseline_topology.log` |
| R10 新后端合同/拓扑 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest tests.test_round10_rest_contract tests.test_round10_topology_contract -v`（分别复跑） | `test_round10_rest_contract` **Ran 11 tests in 41.009s — OK**；`test_round10_topology_contract` **Ran 8 tests in 0.007s — OK**；覆盖 v2 初绑、两轮编辑、端点轴不变、report/`editable.blend` 恢复、损坏/缩放父节点/多 skin/IBM、preserve/local/full+锁区、估算候选人工确认、失败候选保持、缓存与旧工具链不命中 | 本轮命令输出；`/tmp/was_r10_full.log` |
| 旧后端定向回归（保留项） | `unittest tests.test_p1_e2e`；`tests.test_round9_bone_edit tests.test_round9_anatomical_fit`；`tests.test_round8_actions_preserve`；`tests.test_round6_skin_sets` | `test_p1_e2e` **9/9 OK 37.219s**；r9 bone+anatomical **11/11 OK 52.321s**；r8 actions preserve **5/5 OK 49.539s**；r6 skin sets **8/8 OK 1.502s** | 本轮命令输出 |
| 完整后端 + 前端构建（本轮最终） | `apps/warfire_asset_studio/scripts/run_tests.sh` | `Ran 214 tests in 532.028s — OK`；**旧 195 项全部保留 + 本轮 19 项，无 FAIL/ERROR/skipped**；随后 `vue-tsc --noEmit`、Vite production build **103 modules / built in 1.05s**（仅既有 GlbViewer >500 kB chunk warning） | `/tmp/was_r10_full.log` |
| 真实端点 CSV / Blender 5.3.1 / Godot 4.8 | `PYTHONPATH=... python apps/warfire_asset_studio/tests/round10_rest_roundtrip_probe.py` | `ROUND10_REST_ROUNDTRIP_OK`：bent_elbow 初绑 v0002→右肘 +10 mm v0003→+12 mm v0004→追加 `idle` v0005；未动端点最大漂移 **0.0 m**、共享分叉最大间隙 **0.0 m**；最终 `actions=[elbow_test,idle]` 且 Godot `deformation_checks` 覆盖两段；原件只读 | `docs/warfire_asset_studio/evidence/round10/rest_endpoint_roundtrip.csv`、`rest_roundtrip_summary.json`；本轮输出 |
| 真实 Chrome 拓扑/显示/镜像/取消 | `round10_skeleton_editing_ui.py` | `ROUND10_SKELETON_EDITING_UI_OK`：颈根共享肩锁 32.0 px、骨盆骨段双端 27.81/28.20 px、双髋 offset 32.56/37.94 px 且髋宽 55.78→55.53 px、移动子树手骨 17.99 px、镜像 9.0 px、撤销两次恢复、Esc 取消、8 px 命中/28 px 不命中、joint 11 px/pick 20 px、正/侧/背/聚焦；0 browser error | 本轮命令输出；页面截图证据见 `build/warfire_asset_studio_ui/round9_bone/`（`round9_bone_editor_ui.py` 复跑） |
| 真实 Chrome FK/IK/隔离/共享向量 | `round10_pose_preview_ui.py` | `ROUND10_POSE_PREVIEW_UI_OK`：Python↔TS 共享向量 neck/hips/thigh.L/mirror 逐点一致；FK 尾部投影变化；IK 可达弯角 77.643°、骨长误差 3e-8 m、目标误差 4e-8 m；过远 5.0°、过近 150.0° 夹紧；末端指针目标变化；版本数保持 2；隔离仅 2 骨；480×800 姿态面板无横向溢出（480/480）且 3 个目标输入可用；0 browser error | `build/warfire_asset_studio_ui/round10_pose/01_fk_pose_1440x900.png` … `06_pose_480x800.png` |
| 真实用户厚衣/重叠/近远/撤销 | `round10_thick_snap_ui.py`（`textured_mesh.glb` 仅复制到临时目录） | `ROUND10_THICK_SNAP_UI_OK`：侧视吸附厚度 0.208941 m、候选 3、锚点深度差 0.045317 m、屏幕 y 221.66→209.66、单步撤销；原件 SHA `31ba6714…efe8` 与临时副本不变；0 browser error | `build/warfire_asset_studio_ui/round10_snap/01_thick_side_far_1440x900.png` … `04_thick_side_undo_1440x900.png` |
| 估算 rest 人工确认 UI | `round10_legacy_confirm_ui.py`（`mannequin_rig.glb` 老元数据） | `ROUND10_LEGACY_CONFIRM_UI_OK`：候选 v0002 state=candidate/estimated，latest 保持 v0001；候选框明确“估算 rest”与“待人工确认”；点击确认后 latest=v0002、`rest_confirmation_status=confirmed`、记录 actor/reason；原件 SHA `465e5fb0…1373e` 不变 | 本轮输出 |
| 既有 UI 回归 | `round9_bone_editor_ui.py`；`round9_settings_ui.py`；`ui_smoke.py` | `ROUND9_BONE_EDITOR_UI_OK`（中文标签 64.13×30.50→83.57×39.75 px、callout、底部布局、步进不跑值、1440/480/浅色）；`ROUND9_SETTINGS_UI_OK`（3 项工具、9 种 reason_code、4 尺寸、浅色、滚动）；`UI_SMOKE_OK`（18 图、0 browser error） | `build/warfire_asset_studio_ui/{round9_bone,round9_settings,screens}/` |

| Release 重建（当前整改树，未 commit） | `PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$HOME/.cargo/bin:$PATH" apps/warfire_asset_studio/scripts/build_app.sh release` | **PASS**：`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97`；`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90590471`；`WAS_RELOCATED_SMOKE_OK`；Tauri bundle 85.41 MiB，默认 `dist/Warfire Asset Studio.app` 92M；`WAS_APP_READY` | `/tmp/was_r10_build.log`；`apps/warfire_asset_studio/dist/Warfire Asset Studio.app` |
| 可选安装，严格签名与 `package_verify` | `apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build`；两份 `codesign --verify --deep --strict --verbose=2`；`/usr/bin/python3 apps/warfire_asset_studio/scripts/package_verify.py "$HOME/Applications/Warfire Asset Studio.app" --smoke` | **PASS**：安装 `~/Applications/Warfire Asset Studio.app` 92M，`.previous` 保留；dist 与安装副本均 `valid on disk` / `satisfies its Designated Requirement`；安装副本 `WAS_BUNDLE_VERIFY_OK files=2405 ... bytes=90590471` 与 `WAS_RELOCATED_SMOKE_OK`；sidecar cleanup residual=0 | `/tmp/was_r10_install.log`；本轮命令输出 |
| 源码→Release→安装源码同步 | `python3 apps/warfire_asset_studio/tests/package_source_sync.py --repo . --bundle "apps/warfire_asset_studio/dist/Warfire Asset Studio.app" --installed "$HOME/Applications/Warfire Asset Studio.app" --json`；`... --self-test` | **PASS**：自测 4/4；源码 35 文件，Release **35/35** 匹配、安装副本 **35/35** 匹配，`missing=[] extra=[] mismatch=[]`；`generation_sha256=402dd04d…3888e5` | 本轮命令输出 |

**未执行/未宣称**：真实人工美术验收、正式复杂资产四足/骑乘/战车正式 GLB 复核（本轮未改 P5）、提示词 3/4、52 根精细指纹模板、手指/指缝（标准 18 骨无手指）、Blender 4.3.2 实机、收费 API、上传资产、TRELLIS.2、长时大批量压测、对外 Developer ID/公证分发。R9-03/R9-04/R9-05 与 R10 全部保留“整改中/待复验”，等待监督方独立复验。

## R9-02 用户反馈追加：中文骨骼标签与缩放跟随（2026-12-27，开发自测 / 待复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 前端类型检查 | `PATH=/Users/wangchangdian/.nvm/versions/node/v24.15.0/bin:$PATH npm --prefix apps/warfire_asset_studio/frontend run typecheck` | **PASS**：`vue-tsc --noEmit` exit 0 | 本轮命令输出 |
| 前端生产构建 | `PATH=/Users/wangchangdian/.nvm/versions/node/v24.15.0/bin:$PATH npm --prefix apps/warfire_asset_studio/frontend run build` | **PASS**：101 modules transformed；产物含 `右前臂`、`wasBoneLabelText`、`sizeAttenuation:!0`；仅既有 GlbViewer >500kB warning | `frontend/dist/assets/utils-*.js`、`GlbViewer-*.js` |
| 真实 Chrome 骨骼编辑回归 | `apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round9_bone_editor_ui.py` | **`ROUND9_BONE_EDITOR_UI_OK`**（exit 0）：标签文本“右前臂”；默认屏幕尺寸 64.57×30.71px，滚轮放大后 84.33×40.11px，拉回后恢复；拖关节实时更新/单次撤销、步进单次不跑值、空白处旋转视角 `delta_px=13.21`、1440×900/480×800/浅色均继续通过；browser errors `[]` | `build/warfire_asset_studio_ui/round9_bone/02_bone_edit_1440x900.png`、`02a_bone_labels_zoom_1440x900.png` 及同目录其余回归截图 |
| Release 重建 | `apps/warfire_asset_studio/scripts/build_app.sh release` | **PASS**：从当前源码重新 `npm ci` + Vite build + Tauri release bundle；`WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`；`WAS_RELOCATED_SMOKE_OK`；`WAS_APP_READY apps/warfire_asset_studio/dist/Warfire Asset Studio.app`；磁盘 92M | 本轮构建输出；`dist/Warfire Asset Studio.app` |
| 可选安装同步与签名 | `apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build`；双份 `codesign --verify --deep --strict --verbose=2` | **PASS**：`WAS_INSTALLED ~/Applications/Warfire Asset Studio.app`；dist 与安装副本均 `valid on disk` / `satisfies its Designated Requirement`；`Identifier=com.warfire.assetstudio`、`Signature=adhoc` | 本轮命令输出 |

**本轮范围说明**：改动仅涉及前端骨骼标签渲染、显示诊断和对应 UI 回归夹具；未改动后端处理逻辑或质量阈值。未重跑后端 195 项全量（上一轮实测保留为历史证据），不计作本轮复跑。R9-02 状态维持 **整改中/待复验**。

## R9-02 用户反馈追加：选中骨标签外置箭头与底部提示布局（2026-12-27，开发自测 / 待复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 前端类型检查 | `PATH=/Users/wangchangdian/.nvm/versions/node/v24.15.0/bin:$PATH npm --prefix apps/warfire_asset_studio/frontend run typecheck` | **PASS**：`vue-tsc --noEmit` exit 0 | 本轮命令输出 |
| 前端生产构建 | `PATH=/Users/wangchangdian/.nvm/versions/node/v24.15.0/bin:$PATH npm --prefix apps/warfire_asset_studio/frontend run build` | **PASS**：101 modules transformed；RiggingView/GlbViewer 产物更新；仅既有 GlbViewer >500kB warning | 本轮构建输出 |
| 真实 Chrome 交互回归 | `apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round9_bone_editor_ui.py` | **`ROUND9_BONE_EDITOR_UI_OK`**（exit 0）：callout 可见，标签中心 `(119.77,201.78)`、模型中心 `(375.0,305.5)`、横向距离 255.23px；箭头 `(238.15,201.78)→(151.83,201.78)`、长 86.32px，起点为选中骨中点、终点在标签边缘；放大后 callout 仍可见、标签未越界；底部布局初始/编辑/480 均为 `below=true, overlap=false, buttonOverlap=0`；原拖拽/撤销/步进/旋转、0 browser error 全保留 | `build/warfire_asset_studio_ui/round9_bone/01_entity_bones_1440x900.png`、`02_bone_edit_1440x900.png`、`02a_bone_labels_zoom_1440x900.png`、`05_bone_page_480x800.png` |
| Release 重建 | `apps/warfire_asset_studio/scripts/build_app.sh release` | **PASS**：从当前源码重新 `npm ci` + Vite build + Tauri release；`WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`；`WAS_RELOCATED_SMOKE_OK`；dist 92M | 本轮构建输出；`apps/warfire_asset_studio/dist/Warfire Asset Studio.app` |
| 可选安装同步 | `apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build` | **PASS**：`WAS_INSTALLED ~/Applications/Warfire Asset Studio.app`；dist 与安装副本 `valid on disk` / `satisfies its Designated Requirement` | 本轮命令输出 |

**范围说明**：本次仍未修改后端处理逻辑或质量阈值，未重跑后端 195 项全量；R9-02 状态维持 **整改中/待复验**；已按用户指令本地提交（未 push）。

## 第九轮监督整改实跑记录（2026-12-27，开发自测 / 待复验）

> 基线：提交 `01514011cc058800cfdb73ecadf5fce5c08ce67c` 之上的未提交 R8/R9 工作树。所有测试在临时 workspace/临时 GLB 副本运行；未改 `.supervision/`、未调用收费 API、未安装 TRELLIS.2；原始用户 GLB/夹具只读。

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| R9-01 失败回归（修复前） | `PYTHONPATH=... .venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round9_anatomical_fit.Round9AnatomicalFitTests.test_textured_mesh_reports_anatomical_fit_instead_of_bbox_template -v`（旧绑定实现） | `Ran 1 test in 1.442s`、`FAILED (failures=1)`：`AssertionError: None is not an instance of <class 'dict'>`（旧报告无 `anatomical_fit`，仍以包围盒模板直线放行） | 本轮命令输出 |
| R9-01 贴合与专项回归（修复后） | `PYTHONPATH=... .venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round9_anatomical_fit -v`；直接 Blender 副本输出 `/tmp/was_r9_finalmetrics_report.json` | **`Ran 7 tests ... OK`**：`textured_mesh`、`mannequin_static`、`white_mesh`、3 个不同比例/姿态参数人形全部真实 Blender 绑定/形变通过；单椭球低置信度被 `needs_manual_rig_review` 阻断；真实 API textured rig 发布 v0002/manifest `anatomical_fit`、同参重跑 cache_hit、低置信度 API failed 仍仅 v0001/无 v0002/无 pointer。最终 `textured_mesh` Blender 5.3.1 实测：`rig-anatomical-fit-v1 status=passed confidence=0.9190`、`max_terminal_outside_m=0.001487`、`min_segment_inside_ratio=0.9512`、`max_joint_centerline_deviation_m=0.03243`、左右长度误差 `0.0508`；24,696 顶点 0 未绑定/Top4/最大误差 `4.66e-08`、右肘位移 `0.533712m`；左右肘/腕/指尖/膝/踝均落到真实肢体中心线，旧固定比例直线与越界末端已替换 | `/tmp/was_r9_finalmetrics_report.json`、`/tmp/was_r9_finalmetrics.log`、`/tmp/was_r9_backend_full.log` |
| R9-02 骨骼编辑后端（修复前→后） | 修复前从 `HEAD` 临时解包旧后端运行新回归 `test_bone_edit_api_rejects_display_only_and_invalid_payloads_before_queueing`；修复后 `PYTHONPATH=... .venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round9_bone_edit -v` | 修复前 **`Ran 1 test in 0.207s FAILED (failures=4)`**：旧 `JobCreateBody.type` 与 `JOB_TYPES` 无 `bone_edit`，display_only/空 edits/非法坐标/未知骨均只得到 FastAPI `literal_error ... mesh_repair/weight_edit`、没有 R9 结构化拒绝；修复后 **`Ran 4 tests in 36.915s ... OK`**（含真实 Blender 5.3.1、Godot 4.8、`textured_mesh.glb` 临时副本 rig→bone_edit，原 SHA 不变、候选不自动发布、人工确认后才切 current、`was_bone_rest` 末端长度往返） | `/tmp/was_r9_bone_pretest.log`、本轮定向输出 |
| R9-02 真实浏览器 UI | `apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round9_bone_editor_ui.py` | **`ROUND9_BONE_EDITOR_UI_OK`**：真实临时 workspace/后端兼容 `mannequin_rig`；八面体骨段/球形关节/分色/X-ray 可见；编辑模式、数值 -0.49→-0.47、撤销/重做/重置、保存候选、刷新回看、人工确认、动画页骨骼叠加均通过；1440×900 与 480×800 无横向溢出、浅色可读、浏览器错误 `[]`；最终重跑 exit 0、asset `asset_3190dc1ca8ea`、候选 v0002/current 仍 v0001 | `/tmp/was_r9_bone_ui.log`、`build/warfire_asset_studio_ui/round9_bone/01_entity_bones_1440x900.png` … `07_animation_bones_1440x900.png` |
| R9-02 骨骼视觉微调（用户反馈略粗） | `threeBoneOverlay.ts` 半径因子调整后运行 `vue-tsc --noEmit`、`vite build`、`round9_bone_editor_ui.py`、`build_app.sh release`、`install_app.sh --no-build`、dist 严格 `codesign` | 骨段半径因子 `0.028→0.022`（-21.4%）、关节 `0.039→0.031`（-20.5%）；前端 typecheck/build（98 modules）通过；**`ROUND9_BONE_EDITOR_UI_OK`**（exit 0，0 error，重新生成 7 张截图，1440/480/浅色仍通过）；Release 重建 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、`WAS_RELOCATED_SMOKE_OK`、dist 严格签名 valid、可选安装更新成功；状态仍为整改中/待复验 | `/tmp/was_r9_bone_ui_slim.log`、`/tmp/was_r9_boneslim_build.log`、`/tmp/was_r9_boneslim_install.log`、`build/warfire_asset_studio_ui/round9_bone/02_bone_edit_1440x900.png` |
| R9-02 骨骼交互与数字微调（用户反馈灵活性/失控） | `round9_bone_editor_ui.py` 扩展真实 CDP 鼠标拖关节、空白拖转视角、自定义步进按钮多次采样、面板实时值/单次撤销；`vue-tsc --noEmit`、`vite build`、`build_app.sh release`、`install_app.sh --no-build` | **`ROUND9_BONE_EDITOR_UI_OK`**：编辑态无原生 number 输入、无 X/Y/Z 轴按钮，`贴合模型` 默认开；真实拖 `forearm.R` 关节期间面板 `[-0.49,1.38,0,-0.74,1.38,0] → [-0.3808,1.3265,0.0107,…]`，撤销恢复原值；空白处左键拖 60px，选中骨屏幕投影移动 `13.21px`（相机旋转生效）；自定义 ▲ 单次 `-0.49→-0.48`，等待 0.9s 保持 `-0.48` 不再跑值，▼ 恢复 `-0.49`；typecheck/build（101 modules）通过；1440/480/浅色/0 浏览器 error；Release 重建 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、`WAS_RELOCATED_SMOKE_OK`、严格签名，dist/可选安装已更新 | `/tmp/was_r9_bone_ui_flex.log`、`/tmp/was_r9_bonflex_build.log`、`/tmp/was_r9_bonflex_install.log`、`build/warfire_asset_studio_ui/round9_bone/02_bone_edit_1440x900.png`、`02b_bone_controls_1440x900.png` |
| R9-03/R9-04 UI 回归（修复前→后） | `backend/.venv/bin/python apps/warfire_asset_studio/tests/round9_settings_ui.py` | 修复前 `RuntimeError: optional tool count is missing or wrong: ''`；修复后 **`ROUND9_SETTINGS_UI_OK`**：真实后端 3 项可选工具、UniRig/Kimodo `home_missing` 两页显示“未安装/未配置”；9 个 reason_code 映射；只有 `weights_missing` 显示“缺少模型权重文件”；1440×849/1024×768/820×768/480×800、浅色、键盘 PageDown 46px、滚轮 33px、配置按钮可用、浏览器错误 `[]` | `build/warfire_asset_studio_ui/round9_settings/` |
| R9-03 后端环境回归 | `... -m unittest discover -s apps/warfire_asset_studio/backend/tests -p 'test_supervision_environment.py' -v`；前端 `vue-tsc --noEmit`、`vite build` | `Ran 18 tests in 2.429s — OK`；typecheck exit 0；Vite `97 modules transformed, built in 988ms`（仅既有大 chunk 警告） | 本轮定向输出 |
| R9-05 便携交付回归（修复前→后） | `python3 -m unittest discover -s apps/warfire_asset_studio/backend/tests -p 'test_round9_portable_app_delivery.py' -v`、`bash -n apps/warfire_asset_studio/scripts/build_app.sh` | 修复前 `4/4 FAILED`；修复后 **`Ran 4 tests in 0.011s — OK`**、`BUILD_APP_SYNTAX_OK`、`PUBLISH_PYTHON_SYNTAX_OK` | `/tmp/was_r9_backend_full.log` |
| 旧回归基线 | `unittest` 显式运行旧 22 个后端模块（不含新增 `test_round9_*`） | **`Ran 180 tests in 734.615s — OK`**；旧 159 + R8 21 全保留，无 FAIL/ERROR/skipped；含真实 Blender 5.3.1/Godot 4.8 渲染、骑乘/双车/轮轴/姿态、两份用户 GLB 正例 | `/tmp/was_r9_legacy_backend.log` |
| 全量后端 discover（R9 最终） | `PYTHONPATH=... python -m unittest discover -s apps/warfire_asset_studio/backend/tests -v` | **`Ran 195 tests in 656.502s — OK`**（195/195，无 FAIL/ERROR/skipped；旧 180 全保留 + R9 新 15：anatomical 7 + bone_edit 4 + portable 4）；含真实 Blender 5.3.1 / Godot 4.8、渲染/骑乘/双车/轮轴/姿态、两份用户 GLB、R9 拟合/骨骼候选/便携契约全部通过 | `/tmp/was_r9_backend_full.log` |
| R9-05 最终 Release/搬迁启动 | `build_app.sh release`、`codesign --verify --deep --strict`、`package_verify.py <dist> --smoke`、可选 `install_app.sh --no-build`、复制到临时 Downloads 后 `open -na` 并查 `/api/health` | **Release 重建成功**：前端 98 modules built，Cargo release built，`WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.27 MiB；固定产物 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app` 磁盘 94,000 KiB（`du -sh` 92M），严格 `codesign --verify --deep --strict`：`valid on disk` + `satisfies its Designated Requirement`；对 dist 再跑 `package_verify --smoke` 同 bundle 校验并 `WAS_RELOCATED_SMOKE_OK`。可选安装 `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，严格签名/verify 通过）。`package_source_sync.py --bundle <dist> --installed ~/Applications/...`：**33/33 release、33/33 installed、0 missing/extra/mismatch**。临时用户 Downloads 副本 `/tmp/was_r9_relocated_user.Sy13HD/Downloads/Warfire Asset Studio.app` 经 `open -na` 实际启动：主进程 PID 99423 与内置后端 PID 99443 均来自 `/private/tmp/.../Downloads/Warfire Asset Studio.app/Contents/...`，后端命令为 `.../Contents/Resources/was/runtime/python/bin/python3.13 -P -m warfire_asset_studio --host 127.0.0.1 --port 0 --workspace '/Users/wangchangdian/Library/Application Support/Warfire Asset Studio/workspace'`（不引用仓库/`~/Applications`/`.venv`），监听 `127.0.0.1:52495`，`GET /api/health` → `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`；测试后进程已停止、`package_cleanup --all --verify-none` → `found=0 residual=0 verify=ok`、临时副本已清理 | `/tmp/was_r9_build.log`、`/tmp/was_r9_codesign.log`、`/tmp/was_r9_package_verify_dist.log`、`/tmp/was_r9_install.log`、`/tmp/was_r9_source_sync.json`、`/tmp/was_r9_relocated_processes.log`、`/tmp/was_r9_relocated_lsof.log`、`/tmp/was_r9_relocated_health.json`、`/tmp/was_r9_final_cleanup.log` |

## 第八轮监督整改实跑记录（2026-12-27，开发自测 / 待复验）

> 基线：提交 `01514011cc058800cfdb73ecadf5fce5c08ce67c` 之上的未提交整改工作树；监督快照 `/tmp/was_r8_audit`。所有测试在临时 workspace/临时 GLB 副本运行；未改 `.supervision/`、未调用收费 API、未安装 TRELLIS.2；原始用户 GLB/夹具只读。

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| R8-01/02 新回归（修复前） | `PYTHONPATH=... .venv/bin/python -m unittest ...test_round8_animation_gate -v`（修复前代码） | `Ran 10 tests in 91.688s`、`FAILED (failures=21)`：later bad clip/explicit expected_action、重名/额外声明、all-root 名称豁免、刚性轮轴无采样、r6 工具链均按预期失败 | `/tmp/was_r8_gate_pre.log` |
| R8-05 新回归（修复前） | `... test_round8_actions_preserve -v`（修复前代码） | `Ran 3 tests in 24.764s`、`FAILED (failures=3)`：原始 mannequin 加 idle 后旧动作损坏且只验 idle；坏保留片段 batch 仍 passed；两好片段缺检查；旧 r6 cache 回归在 r8 快照下 `Ran 2 tests in 4.896s FAILED (failures=3)` | `/tmp/was_r8_actions_pre.log`、`/tmp/was_r8_old_cache_pre_snapshot.log` |
| R8-06 新回归（修复前） | `... test_round8_environment ... test_supervision_environment.BlenderCompatibilityProbeTests -v` | `Ran 6 tests in 2.460s`、`FAILED (failures=2, errors=1)`：4.3.2 仍 ready；新矩阵 API 尚未存在 | `/tmp/was_r8_env_pre.log` |
| R8 新回归（修复后） | `... test_round8_animation_gate test_round8_actions_preserve test_round8_environment test_round8_history_inventory -v` | **`Ran 21 tests in 173.117s`、`OK`**：R8-01 全覆盖/声明一致/失败无版本指针缓存；R8-02 全部名称同判 `zero_motion`、真实纯根与刚性轮轴有采样证据；R8-05 原始/两好/坏保留/旧 r6 v0002/v0003 缓存均通过；R8-06 仅 5.3.1 验证矩阵；历史 inventory 只读 | `/tmp/was_r8_all_new_post.log` |
| 监督独立探针同源复跑（复制 `/tmp`，未改 `.supervision/`） | `r8_independent_probe.py`、`check8.py`（复制 `/tmp/was_r8_dev_check8.py`，cwd=backend） | `r8_independent_probe.py`：control_bend/two_good/true_pure_root_motion 通过并有全部片段证据，good_first_bad_second/good_bad_good_middle/bad_first_good_explicit 等全部 failed/无 pointer；`check8.py`：last_bad/first_bad/only_bad/renamed/all_root 全部 job failed/仅 v0001 | `/tmp/was_r8_dev_independent_probe.log`、`/tmp/was_r8_dev_probes/.supervision/evidence/round8/r8_independent_probe_result.json`、`/tmp/was_r8_dev_check8.log` |
| R8-05 真实 Blender 5.3.1/Godot 4.8 探针 | `/tmp/was_r8_dev_probes/r8_mannequin_{single_preserve_batch,two_good_batch,batch,independent}_probe.py` | 原始 `mannequin_rig` + idle：batch passed，`elbow_test` 1.0s/max_deformation 0.286036m、idle 1.0s/0.035610m，两段均在 `deformation_checks`；两好片段+idle 三段均 1.0s/通过；好+坏保留片段 rig 均 failed（仅 v0001/无 pointer）；`elbow_test` 原 v0002 0.252751m，重采样后 0.286036m | `/tmp/was_r8_dev_mannequin_single.log`、`/tmp/was_r8_dev_r8_mannequin_*.log`、`/tmp/was_r8_dev_probes/.supervision/evidence/round8/*.json` |
| R8-06 环境策略探针 | `/tmp/was_r8_dev_probes/r8_environment_policy_probe.py` | 真实 Mac Blender 5.3.1：`ready=true/version_supported=true/offline_ready=true/capability_verified=true`；4.2.10/4.3.2/4.4.0/5.2.0/5.3.0/5.3.2/5.4.0 shim 全部 `blocked`、`version_supported=false`、`offline_ready=false`、能力探测 skipped | `/tmp/was_r8_dev_env_probe.log`、`/tmp/was_r8_dev_probes/.supervision/evidence/round8/r8_environment_policy_result.json` |
| 真实旧 workspace 只读 inventory | `PYTHONPATH=... .venv/bin/python -m warfire_asset_studio.history_inventory --workspace "$HOME/Library/Application Support/Warfire Asset Studio/workspace" --output /tmp/was_r8_history_inventory.json` | `read_only=true, writes_performed=false`；1 资产 `textured_mesh`、3 版本、2 派生版本 v0002/v0003 均 `recheck_required=true`（`legacy_or_missing_animation_rule_version`、`animation_coverage_incomplete`）；DB SHA-256 前后均为 `312028383965744ab334d8cfedd5cc246ea08f04f4ebbb773e16dc3e397e6470`，无 WAL/SHM 新文件 | `/tmp/was_r8_history_inventory.json`、`docs/warfire_asset_studio/ROUND8_HISTORY_RECHECK.md` |
| 定向旧回归 | `test_round5_integrity`、`test_p6_remediation`+`test_p1_e2e`、`test_round5_binding`+`test_round5_mounts`、`test_p2_batch`+`test_round5_render`、`test_p3_render`、`test_round2_core`+`test_round3_core`+`test_supervision_remediation`+`test_round5_publish`、`test_p4_generation`+`test_p5_mounts` 等 | 均 OK：R5 完整性 10/10（27.383s）、P6+P1 13/13（66.962s）、R5 binding+mounts 15/15（30.234s）、P2+R5 render 24/24（56.737s）、P3 6/6（64.788s）、core 32/32（14.399s）；真实渲染/缓存隔离/骑乘/双车/轮轴/姿态保持通过；`test_tool_config` 与 `test_round6_skin_sets` 已同步 r7/5.3.1 政策后 9/9 OK | `/tmp/was_r8_existing_*.log` |
| 完整后端回归（最终） | `PYTHONPATH="$PWD/apps/warfire_asset_studio/backend" apps/warfire_asset_studio/backend/.venv/bin/python -m unittest discover -s apps/warfire_asset_studio/backend/tests -v` | **`Ran 180 tests in 490.653s`、`OK`**（旧 159 项全部保留且通过 + 新增 R8 21 项；无 FAIL/ERROR/skipped）；包含真实 Blender 5.3.1/Godot 4.8 绑定、动作、渲染、骑乘/双车/轮轴/姿态与用户两份 GLB 正例 | `/tmp/was_r8_backend_full.log` |
| 用户两份 GLB 真实 rig 复跑 | `/tmp/was_r8_dev_user/r7_user_outputs_probe.py`（复制 `/tmp`，BASE=当前工作树） | `textured_mesh.glb` 原件 SHA 不变，rig passed/v0002，输出 SHA `30922672…0ac99a`、18骨/24715加权/0未绑定；`white_mesh.glb` 原件 SHA 不变，rig passed/v0002，输出 SHA `250fed16…b2bb42`、18骨/77455加权/0未绑定（拓扑 4 退化警告保留） | `/tmp/was_r8_dev_user_outputs.log`、`/tmp/was_r8_dev_user/r7_user_outputs_result.json` |
| R8 工作树内部包重建/安装（开发侧自测，待复验） | `build_app.sh release`；`install_app.sh "$HOME/Applications" --no-build`；`package_verify.py --smoke`；`codesign --verify --deep --strict`；`package_source_sync.py`；`open -na ...` | `WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`；`WAS_RELOCATED_SMOKE_OK`；Tauri 85.16 MiB/磁盘 92M；Release 与安装副本严格 `codesign` valid；安装副本 `package_verify --smoke` 通过；源码/Release/安装包后端 **31/31** 一致（新增 `history_inventory.py`）；新包 PID 58960/内置后端 PID 58966（`127.0.0.1:52784`），`/api/health` 返回 `ok=true`。该包仅供内部自测，不替代监督独立复验 | `/tmp/was_r8_build.log`、`/tmp/was_r8_install.log`、`/tmp/was_r8_package_verify_installed.log`、`/tmp/was_r8_source_sync.json` |

**监督状态**：以上均为开发方自测，**R8-01/R8-02/R8-05/R8-06 保持“整改中/待复验”**；等待监督方基于新冻结快照独立复验后决定是否关闭。R8-03/R8-04 仅审计记录；未实跑真实 Blender 4.3.2；未调用收费 API/长时大批量压测；历史坏版本不自动删除/覆盖。

## 第七轮独立复验与提交后重建实跑记录（2026-12-27）

> 监督方第七轮独立复验基于 `c8fc778` 之上的整改工作树冻结快照 `/tmp/was_r7_audit`；开发方随后按用户明确指令本地提交并重建。以下区分监督方结果与开发方提交后实跑结果。

| 范围 | 命令 / 依据 | 实际结果 | 证据 |
|---|---|---|---|
| 第七轮独立复验关闭结论 | `.supervision/ROUND7_REPORT.md`、`HANDOFF_ROUND7.md` | **R6-01 独立复验通过并关闭，R5-01 一并关闭，本轮无新增未关闭问题**；两个畸形变体与额外边界变体均检查失败/导入 400/无资产版本任务指针；冻结快照后端全量 159/159 OK（296.240s）、R6 回归 8/8、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB 绑定/发布/形变、真实浏览器 UI 13/13、前端 typecheck/build、Release 严格签名与源码同步 30/30 均通过 | `.supervision/ROUND7_REPORT.md`、`.supervision/HANDOFF_ROUND7.md`（只读，未修改） |
| 本地提交 | `git commit`（显式路径暂存，未使用 `git add -A`） | `29f25cb57b415f098af7a38701678ff675f88b58` `完成 Warfire Asset Studio 第五、六轮监督整改`；49 个文件（40 修改 + 9 新增）；未提交 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物、`WarfireAssetStudio/` 交接包文档改动；未 push | `git show --stat 29f25cb57b415f098af7a38701678ff675f88b58` |
| 提交后前端构建与 Release 重建 | `apps/warfire_asset_studio/scripts/build_app.sh release`（提交后工作树，`git status -- apps/warfire_asset_studio` 为空） | `vue-tsc --noEmit && vite build` → **built in 1.01s**；`WAS_RUNTIME_IMPORT_OK`；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`；`WAS_RELOCATED_SMOKE_OK`；严格 `codesign` valid；Tauri 85.13 MiB / 磁盘 92M | `/tmp/was_commit_29f25cb_build.log` |
| 重新安装 | `apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build` | staging 与最终安装副本均 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、严格签名有效；`WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M）；`.previous` 保留；`WAS_SIDECAR_CLEANUP scope=installed found=0 terminated=0 residual=0 verify=ok` | `/tmp/was_commit_29f25cb_install.log` |
| 独立验签与 `package_verify` | `codesign --verify --deep --strict --verbose=2`（Release 与安装副本）；`package_verify.py "$HOME/Applications/Warfire Asset Studio.app" --smoke` | Release 与安装副本均 `valid on disk` + `satisfies its Designated Requirement`（RC=0）；安装副本 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683` + `WAS_RELOCATED_SMOKE_OK` | `/tmp/was_commit_29f25cb_package_verify_installed.log`、本次输出 |
| 源码同步 | `python3 apps/warfire_asset_studio/tests/package_source_sync.py` | `WAS_SOURCE_SYNC_OK files=30 release=30/30 installed=30/30 generation_sha256=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`；JSON 证据 `/tmp/was_commit_29f25cb_source_sync.json` | 本次输出 |
| 进程清理与新包启动 | `package_cleanup.py --all --verify-none`；`open -na "$HOME/Applications/Warfire Asset Studio.app"`；`/api/health` | 启动前 `found=0 terminated=0 residual=0 verify=ok`，无旧 WAS 后端/预览端口；新包进程 `/Users/wangchangdian/Applications/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio`（PID 69033）与内置后端（PID 69047，`127.0.0.1:59885`）运行；`GET /api/health` → `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`；旧仓库 Release 进程无残留 | 本次输出 |

**保留边界（未写成已验证）**：方案 A 显式拒绝任意 n≥1 的 `JOINTS_n/WEIGHTS_n`（包括数值合法的多组）；真实 Blender 4.3.2 未实机；未调用收费 API、未做长时/大批量压测；未追溯清理旧 workspace 历史已发布坏版本；`white_mesh.glb` 3 边界边/3 退化面输入警告仍在；对外 Developer ID/公证与外部分发许可合规暂缓。

## 第六轮监督整改实跑记录（2026-12-27，开发自测历史；已由第七轮独立复验通过）

> 基线：HEAD `c8fc7788a9a7280a3fd7c4e063b6491b93da9e6d` 之上的整改工作树（后提交为 `29f25cb57b415f098af7a38701678ff675f88b58`）。以下均为第六轮当轮实际执行结果；未修改 `.supervision/`、未调用收费 API/上传资产/安装 TRELLIS.2，原夹具及用户 GLB 只读，测试均在临时 workspace/临时 GLB 副本中进行。

| 范围 | 命令 | 实际结果 | 证据 |
|---|---|---|---|
| R6-01 新回归修复前 | `PYTHONPATH="$PWD/apps/warfire_asset_studio/backend" apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round6_skin_sets -v` | 初始 5 项回归：`Ran 5 tests in 0.291s`、`FAILED (failures=12)`；两个原反例检查器仍 `ok=true`，额外组畸形未被拒绝 | `/tmp/was_r6_pre_fix.log` |
| R6-01 新回归修复后 | 同上（最终 8 项） | **`Ran 8 tests in 1.483s`、`OK`**：duplicate_weight_sum_2/valid_joint_255 拒绝并计数；仅 JOINTS_1/仅 WEIGHTS_1 拒绝；WEIGHTS_1 类型/数量/未 normalized/NaN/Inf/负数/>1/行和全部拒绝；JOINTS_1 类型/数量/有符号/normalized 全部拒绝；非零权重重复关节被报 `duplicate_nonzero_joint_reference`；总权重=1 的数值合法多组仍按方案 A 报 `multiple_skin_influence_sets_unsupported`；单组正例通过且 `rule_version=skin-binding-v3`、`TOOLCHAIN_SIGNATURE` 升 r6 | `/tmp/was_r6_post_fix_final.log`、`test_round6_skin_sets.py` |
| R6-01 监督探针同源复跑 | 将 `.supervision/evidence/round6/r6_extra_weight_set_probe2.py` 复制至 `/tmp` 并仅改 `BASE`/`OUT` 后执行；未改 `.supervision/` | 两变体均 `inspect.ok=false`、`has_skin=false`、导入 HTTP **400**、`unexpected_acceptance=false`：`duplicate_weight_sum_2` 报 `multiple_skin_influence_sets_unsupported: mesh[0] primitive[0] 属性 JOINTS_1/WEIGHTS_1`、`跨组权重和 2.0 未归一化`、重复关节；`invalid_joint_index_in_set_1` 报 `JOINTS_1[0]=255 超出局部关节范围 0..1` 且 `invalid_joint_references=4089` | `/tmp/was_r6_extra_weight_set_result_dev.json`、`/tmp/was_r6_probe_dev.log` |
| R5 完整性/形变定向回归 | `PYTHONPATH=... .venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round5_integrity -v` | `Ran 10 tests in 26.910s`、`OK`：旧坏蒙皮/负权重/脱链/skin 交叉引用、UV、白模与真实 Godot 形变门禁均保持；`all_root` 真实 rig job failed 仅留 v0001 | `/tmp/was_r6_round5_integrity.log` |
| 完整后端回归 | `PYTHONPATH="$PWD/apps/warfire_asset_studio/backend" apps/warfire_asset_studio/backend/.venv/bin/python -m unittest discover -s apps/warfire_asset_studio/backend/tests -v` | **`Ran 159 tests in 300.746s`、`OK`**；原 151 项全部保留且通过，新增 R6 8 项；含真实 Blender 5.3.1 + Godot 4.8：`textured_mesh.glb` 真实绑定/发布、`mannequin_rig/blender_rig` 正例、P5 组合/轮轴/pose 真实回归、`white_mesh.glb` 白模正例 | `/tmp/was_r6_backend_full_final.log` |
| 真实 UI 回归 | `PYTHONPATH=... .venv/bin/python apps/warfire_asset_studio/tests/round5_export_ui_regression.py` | **`ROUND5_EXPORT_UI_OK`，13/13 checks**（23.6s）：GLB-only/atlas-only/空选择、attack 非循环、walk/draw、未知动作显式覆盖、静态、刷新失败不沿用旧结果、重试与散件文案全部通过；真实 Chrome 浏览器错误 0 | `/tmp/was_r6_export_ui.log` |
| 前端构建 | `apps/warfire_asset_studio/scripts/build_app.sh release` 内 `npm ci && npm run build` | `vue-tsc --noEmit && vite build` → **built in 1.67s**，0 错误（仅既有 chunk 体积警告）；未改前端源码 | `/tmp/was_r6_build.log` |
| Release 重建 | `apps/warfire_asset_studio/scripts/build_app.sh release` | `WAS_RUNTIME_IMPORT_OK`；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`；`WAS_RELOCATED_SMOKE_OK`；严格 `codesign valid`；Tauri 85.13 MiB / 磁盘 92M | `/tmp/was_r6_build.log` |
| 安装到 `~/Applications` | `apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build` | staging 与最终安装副本 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90292683`、严格签名有效；`WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M）；`.previous` 保留；`WAS_SIDECAR_CLEANUP scope=installed found=0 residual=0` | `/tmp/was_r6_install.log` |
| 源码/包同步 | `python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test; python3 apps/warfire_asset_studio/tests/package_source_sync.py` | `WAS_SOURCE_SYNC_SELFTEST_OK cases=4`；`WAS_SOURCE_SYNC_OK files=30 release=30/30 installed=30/30 generation_sha256=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5` | 本次输出 |
| 安装副本验证与清理 | `/usr/bin/python3 .../package_verify.py "$HOME/Applications/Warfire Asset Studio.app" --smoke`；`package_cleanup.py --all --verify-none`；`lsof`/`ps` | 安装副本 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90292683` + `WAS_RELOCATED_SMOKE_OK`；cleanup `found=0 terminated=0 residual=0 verify=ok`；无 PPID=1 Python 后端、目标端口无监听 | 本次输出 |

**兼容与阈值说明**：未删除/跳过/xfail 任何既有测试，未降低 0 未绑定顶点、权重和 1e-4、UV、形变、循环等阈值；`rig_control/static_control/blender_rig.glb/mannequin_rig.glb` 及用户 `textured_mesh.glb`（SHA `31ba6714…58efe8`）/`white_mesh.glb`（SHA `22699fb8…af1291`）原文件只读且 SHA 不变。`glb_inspect.py` 仅对额外 `JOINTS_n/WEIGHTS_n`（n≥1）收紧为显式拒绝；单组合法资产行为不变。`TOOLCHAIN_SIGNATURE` r5→r6 与 `skin-binding-v3` 使旧 r5 派生缓存定向失效；对同一 rig 输入分别按 r5/r6 签名计算 cache_key 得不同哈希（`855c679d…` vs `d09f16b1…`），确认旧 r5 键失配；旧单组导入/发布路径保持。

**未验证项与残余风险**：方案 A 不支持多组影响，需完整支持时应另立方案 B 并打通 Godot/Blender 实际采样；未追溯清理旧工作区中 R6 前历史已发布的坏版本；真实 Blender 4.3.2 跨版本实机、正式复杂 GLB/人工美术审核、真实付费 Provider、Tauri 原生桌面人工逐项验收未执行；ad-hoc 包仅本机内部使用。

**监督状态**：**已由监督方第七轮独立复验通过并关闭 R6-01 与 R5-01（见 `.supervision/ROUND7_REPORT.md`）；上表为第六轮当轮开发自测历史记录。**

## 第五轮监督整改实跑记录（2026-12-26 开发自测历史；监督方第六轮已确认除 R5-01 外通过）

> 基线冻结提交 `c8fc7788a9a7280a3fd7c4e063b6491b93da9e6d`；当前工作树未 commit/push，未改 `.supervision/`，未调用收费 API，原始用户 GLB 只读。以下只记录实际执行结果，不自行关闭监督问题。

| 范围 | 命令 | 实际结果 | 证据 |
|---|---|---|---|
| R5-01/02/03 完整性 | `PYTHONPATH=... .venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round5_integrity -v` | 8/8 PASS（43.561s）后再补 2 项集成反例并各自 PASS：weights_absent/negative_weights/skin_detached/second_skin_cross_reference、uv_missing/uv_wrong_set/rig_uv_missing/transform set1 全拒绝；all_root 真实 rig job failed 且只留 v0001；中点回静置、纯根运动、刚性 wheel_roll 正例通过 | 本次输出；`test_round5_integrity.py` |
| R5-11 白模 | 同上 + 直接 import `white_mesh.glb` 临时 workspace | 检查 ok=true 且 mesh warn（边界3/退化3）；默认材质可见；导入分配 v0001；原 SHA `22699f…af1291` 不变 | 本次输出 |
| R5-10 真实贴图人形 | `test_round5_binding.py` 对 `/Users/wangchangdian/Downloads/textured_mesh.glb` 临时副本真实 Blender 5.3.1 + Godot 4.8 | 24,696 顶点、18 骨、0 未绑定、Top4、最大和误差 4.84e-08；体素代理 10,740 顶点；右肘位移 0.487882m、重导入 1955 顶点 >1mm；Godot 64.99999°+形变通过；真实 API 发布 v0002；原 SHA `31ba67…8efe8` 不变 | 本次输出；`/tmp/was_r5_*` 探针日志 |
| R5-09 Blender 兼容 | `test_round5_binding` + `test_supervision_environment` + R5-04 4 项 | 29/29 PASS（54.848s）；5.3.1 真实绑定/动作/装备/骑乘通过；旧无 slots Action 模拟通过；<4.3/缺能力 blocked；真实 4.3.2 二进制本机未安装 | 本次输出 |
| R5-08/R4-03/R4-01/R5-04 后端 | `unittest apps.warfire_asset_studio.backend.tests.test_round5_render -v` | **17/17 PASS（31.614s）**：缓存命中写时复制独立目录且编辑 B 不改 A；错误 action/version 拒绝；时间轴 CAS/统一锁/回滚安全；交换 journal 恢复；逐帧篡改拒绝；events/render_id/report 身份校验；attack 非循环 10 帧、idle/walk 12 帧、未知动作显式 loop | `/tmp/was_main_test_round5_render2.log` |
| R4-04 outbox/CAS | `unittest apps.warfire_asset_studio.backend.tests.test_round5_publish -v` + 监督 outbox 脚本当前树复跑 | 3/3 PASS：aborted/非 pointer_written 永不激活、expected_latest CAS 冲突不改变状态、无 outbox publishing 重启隔离且幂等；独立探针 `aborted_outbox_was_rejected=true` | 本次输出；`/tmp/was_r5_outbox_recheck.json` |
| P5 全动作/pose/profile | 子代理 `unittest tests.test_round5_mounts -v`；主代理真实多 skin 组合回归 | 新回归 8/8 PASS（约47.8s）；profile 快照/篡改/变更拒绝、side必填L/R、逐滚动动作轴/方向/比例/同步、pose 0.5°精确、atomic fail/recover；旧 P5 正例真实战车/马/象 1 项 PASS（43.919s），多 skin 合法组合不被误拒 | 子代理输出；本次 P5 回归输出 |
| 权重笔刷新形变门禁 | `test_p6_remediation.P6RemediationTests.test_weight_brush_preview_normalizes_weights_and_rejects_miss` | 首次失败：导出 GLB 丢弃有效动作姿态轨道，新门禁报 `action=elbow_test max_deformation=0.0m moved=0`；修 `edit_weights.py` 恢复原 Action/slot/旋转模式后 PASS（5.977s） | 本次输出 |
| R4-02 安装器 | `installer_round5.py` + `package_install_rollback.py` | **19/19 + 7/7 PASS**：staging ditto/codesign/verify 失败 cleanup_calls=0 旧 App/服务连续；成功只停 1 次；SIGKILL/孤儿 `.previous-new.*`/轮换失败恢复通过 | 本次输出 |
| R4-06 内部安全 | `PATH=$HOME/.cargo/bin:$PATH package_sbom_licenses.py` | **46 checks PASS**：377/377 Cargo cache、SPDX token 级 NOASSERTION/NONE 拒绝覆盖 Python/npm/Cargo/runtime/app、metadata 证据核对、主机路径/shebang 清理；对外分发/公证暂缓 | 本次输出 |
| 前端构建 | `PATH=$HOME/.nvm/versions/node/v24.15.0/bin:$PATH npm --prefix ... run typecheck && npm ... run build` | PASS；vue-tsc 0 错误，Vite built 1.94s，仅既有 GlbViewer 690.06kB chunk warning | 本次输出 |
| R5-04/05/06/07 真实 UI | `PYTHONPATH=... .venv/bin/python apps/warfire_asset_studio/tests/round5_export_ui_regression.py` | **ROUND5_EXPORT_UI_OK，13/13 checks**（27.98s）：关图集 GLB-only 0 `/renders`、atlas-only、空选择 disabled、attack loop=false/walk true/draw false、未知门禁/显式覆盖、静态、刷新失败零旧文件请求/无成功 toast、重试正确 render/SHA、详情错配拒绝、散件范围文案 | `/tmp/was_main_round5_export_ui.log` |
| R4-05 真实生命周期 UI | `round5_lifecycle_ui_regression.py` | **ROUND5_LIFECYCLE_UI_OK，6/6**（22.08s）：Generation 刷新失败 warning 非成功、patch 乱序不覆盖且失败回滚、Batch 失活不刷新/重激活刷新、Rigging 失活 Ctrl+Z 无响应、Animation 失活旧响应不写回/重激活刷新、失活错误不泄漏 | `/tmp/was_main_round5_lifecycle_ui.log` |
| 旧 UI 正例 | `frontend_remediation_ui.py`；`generation_ui_regression.py`；`a11y_ui.py` | `FRONTEND_REMEDIATION_UI_OK`（480px 13路由、rAF 93/93最终0、0浏览器错误）；`GENERATION_UI_REGRESSION_OK`（5图、0错误）且无成功误报旧断言保持；`A11Y_UI_OK`（0错误） | `/tmp/was_main_round5_{frontend_remediation,generation_regression,a11y}.log` |
| Rust/Tauri | `cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml` | **8/8 PASS** | 本次输出 |
| 最终完整后端回归 | `PYTHONPATH=... .venv/bin/python -m unittest discover -s apps/warfire_asset_studio/backend/tests -v` | **Ran 151 tests in 377.013s — OK**；原有 100 项全部保留，新增第五轮 51 项（P0 完整性/形变、真实绑定、P5、发布 outbox、缓存/导出并发、Blender 探测等） | `/tmp/was_main_round5_backend_final2.log` |
| 真实 128px UI 冒烟 | `PYTHONPATH=... .venv/bin/python apps/warfire_asset_studio/tests/ui_smoke.py` | **UI_SMOKE_OK**：18 张截图、6 资产卡片、浏览器错误 0；真实多帧图集预览与遮罩/时间轴/任务流通过 | `/tmp/was_main_round5_ui_smoke.log` |
| 最终 Release 构建 | `apps/warfire_asset_studio/scripts/build_app.sh release` | `WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90274433`；`WAS_RELOCATED_SMOKE_OK`；严格 codesign valid；`WAS_APP_READY`，Tauri 报告 85.11 MiB/磁盘 92M | `/tmp/was_main_round5_build.log` |
| 最终安装 | `install_app.sh "$HOME/Applications" --no-build` | 新安装器 staging/最终验签与 `package_verify` 通过；仅在 staging 全过后停止旧后端 1 次（`pid=74857`）；`WAS_INSTALLED ~/Applications/...`，`.previous` 保留，磁盘 92M | `/tmp/was_main_round5_install.log` |
| 最终源码/安装包/进程 | `package_source_sync.py --self-test` + `--repo...`；安装副本 `package_verify --smoke`；`package_cleanup --all --verify-none`；lsof/ps | 自测 4/4；工作树/Release/安装 App 后端 **30/30 SHA-256 一致**，`generation.py=402dd04d…d3888e5`；安装副本 `files=2400 macho=98 sbom_packages=514 bytes=90274433` + relocated smoke OK；cleanup found=0 residual=0；目标端口无监听、无 PPID=1 Python、无 staging 残留 | 本次输出 |

## 首轮监督整改（2026-12-26）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 后端全量 | `apps/warfire_asset_studio/scripts/run_tests.sh`（unittest discover + 前端 typecheck/build） | **PASS：57 tests OK（89.868s）**；Vue typecheck 与 Vite production build 通过（94 modules；既有 GlbViewer/Three 单 chunk >500k 非阻断 warning） | 本次运行输出 |
| 后端定向（无 Blender/Godot 快速） | `PYTHONPATH=... python -m unittest apps.warfire_asset_studio.backend.tests.test_supervision_environment apps.warfire_asset_studio.backend.tests.test_supervision_glb -v` | **PASS：22/22（0.060s）**：模板 schema/单一源、可选工具真实探测、GLB 畸形输入、层级 TRS/matrix、根缩放 0.5 等 | unittest 输出 |
| 发布/回滚/缓存专项 | `test_supervision_remediation`（含在 57 项中） | **PASS：7/7**：add_version 失败无孤儿、rename 后 DB 失败可恢复、缓存哈希损坏重建、promote/rollback/import 回滚与审计、取消/原子 PUT/显式版本/损坏 manifest、公开 health/一次性 WS 票据、DB 模板哈希 | unittest 输出 |
| 监督对抗 1 | `apps/warfire_asset_studio/backend/.venv/bin/python .supervision/tests/adversarial_backend.py --repo <repo>` | **PASS**：显式清空装备 ready+remove；异父子装备/动作均未命中旧缓存、生成新版本且 manifest parent 正确 | `.supervision/evidence/` 对应脚本本次运行输出（只读调用） |
| 监督对抗 2 | `... adversarial_equipment_merge.py --repo <repo>` | **PASS**：只替换 `hand.R` 后保留 `hand.L`，结果 `[equipment.bronze_shield, equipment.roman_sword]` | 本次运行输出 |
| 监督对抗 3 | `... adversarial_state_machine.py --repo <repo>` | **PASS：6/6**：排队取消同步、显式 v9999 拒绝、损坏 report -> manifest_corrupt、多行 PUT 404 回滚 revision/override、畸形 GLB 400、node scale 0.5 -> height ratio 0.5 | 本次运行输出 |
| 监督对抗 4 | `... adversarial_publish_recovery.py --repo <repo>` | **PASS**：首次 DB 失败后无孤儿目录，重试成功 | 本次运行输出 |
| 安全边界 | `... security_probe.py --repo <repo>` | **PASS**：Bearer/health/CORS/路径穿越/未知资产/WS 未授权全通过；health 无 Bearer=200 | 本次运行输出 |
| 前端整改专项 | `PATH=...24.15.0... python apps/warfire_asset_studio/tests/frontend_remediation_ui.py` | **PASS：FRONTEND_REMEDIATION_UI_OK**；13 路由 @480px、浅色语义表面、假控件禁用、抽屉、动态标签守卫（动画/装备/Batch/Mounts 脏点、关闭/取消，保存并关闭多守卫落盘）、事件条拖拽并持久化、标签时间恢复、`document.hidden`/IntersectionObserver 停 RAF、45 次启动/45 次停止、音频 1/1、生命周期最终归零、blob 租约释放、WS URL 仅 `ticket=`、版本回滚确认与真实 API 切换 | `build/warfire_asset_studio_ui/remediation/` 6 张截图；本次输出 |
| 完整真实浏览器冒烟 | `python apps/warfire_asset_studio/tests/ui_smoke.py` | **PASS：UI_SMOKE_OK**，6 资产卡片、浏览器错误 0；13 页 + 生成确认/图集/骑乘/浅色/响应式共 18 张截图；遮罩像素哈希通过编辑/按钮撤销/按钮重做/快捷键撤销/快捷键重做闭环；新增断言 Compare 两窗 `align-feet=true`、真实比例开启后 `camera-distance` 相等且 >0.5、A/B 米制高度摘要存在 | `build/warfire_asset_studio_ui/screens/` |
| Tauri Rust | `cargo test --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml` | **PASS：3/3**（repo root、bundled layout、CSPRNG token 64 hex） | 本次运行输出 |
| 工具路径配置 | `test_tool_config.py` + `test_supervision_environment.py` | **PASS 14/14**：未确认 409、相对路径/不可执行拒绝、假 Blender/Godot 版本探测、UniRig/Kimodo 清单权重许可检测、清空恢复；后端全量包含该测试 | unittest 输出 |
| Ark P4 续作 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_p4_generation -v`（fake httpx，无网络） | **PASS 6/6**：仅参考图→静态 GLB（纯文字 `image_required`）；`model + content(text + image_url[])` 请求体；HTTPS 参考图 URL 安全下载/本地副本/原始 URL 优先用于 live；查询 URL 固定 Ark 源；结果下载无 Bearer、HTTPS 公网/大小/哈希校验；无真实网络请求 | `backend/tests/test_p4_generation.py` |
| Release 构建与安装 | `PATH=... apps/warfire_asset_studio/scripts/build_app.sh release`；`install_app.sh ~/Applications --no-build`；安装包内后端独立启动+health/Bearer 冒烟 | **PASS**：`Warfire Asset Studio.app` 63.92 MiB / 磁盘 69M；生产 bundle 无 `was-dev-token`；已安装到 `~/Applications/Warfire Asset Studio.app`；包内 Python/资源在临时工作区启动，health=200、无 Bearer assets=401、Bearer assets=200 | 本次运行输出 |
| 多标签资源探针 | `PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/memory_probe.py` | **PASS：MEMORY_PROBE_OK**：5 标签 ×20 切换；Chrome JS 堆 9,721,752→10,165,560（强制 GC 后 +443,808 bytes，低于 48/64 MiB 保守预算）；渲染循环 61/61、最终活跃 0；blob 5 创建/5 活跃；音频 0/0；浏览器错误 0 | `build/warfire_asset_studio_ui/memory_probe.json` |
| 文档链接/差异检查 | `python3 tools/check_docs_links.py`；`git diff --check`；敏感字符串定向扫描 | **PASS**：`DOC_LINKS_OK files=127 links=819 images=1`；无空白错误；未发现仓库内远端 MySQL 凭证/实际 Ark key 字面量 | 本次命令输出 |

## 既有基线（保留，不替代本轮证据）

- P0 `offline.py` → `OFFLINE_OK`；`engine.py` → `MANNEQUIN_OK`（18 骨/18 bind/65°）；既有 Godot 美术测试 3932 checks。
- P1–P5 历史功能基线：绑定/Godot、批量、96 帧双通道图集/遮罩、模拟生成闸门、骑乘开发夹具均已通过对应 unittest（现包含于本轮后端 57 项回归中）。
- 既有性能探针 `tests/performance_probe.py`：结果保留于 `build/warfire_asset_studio_performance.json` 与 `docs/warfire_asset_studio/PERFORMANCE.md`（不是本轮重新测量）。

## 明确未执行 / 待复验

- **未发起任何真实 Ark/fal 付费请求**（按用户成本约束与自动测试限制）。
- 未在真实 Tauri 桌面窗口人工逐项点击验证整改后的关闭弹窗、工作流拖拽、版本弹窗与预览交互；已执行的是真实 Chrome + 本地 FastAPI/sidecar 逻辑链路。
- 5 标签 ×20 次切换已完成 Chrome JS 堆与生命周期探针（`memory_probe.py`，最终 +443,808 bytes、循环 61/61、最终活跃 0、blob 5/5、浏览器错误 0）；GPU VRAM、Retina 2× 长时间压力尚未测量，不把 JS 堆结果等同于显存。
- 未验证正式复杂美术 GLB 与人工美术审批；开发夹具路线不等于正式资产验收。
- 监督问题 WAS-001–018 均等待监督者独立复验，开发方未关闭任何问题。


## P6 验收缺口补齐最终追加（2026-12-26）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 后端全量 + 前端构建（最终） | `apps/warfire_asset_studio/scripts/run_tests.sh` | **PASS：61 tests OK（106.751s）**；Vue typecheck 与 Vite build 通过（95 modules；既有 GlbViewer 单 chunk >500k 非阻断 warning） | 本次运行输出 |
| 真实资产修复/权重/收剑后端专项 | `PYTHONPATH=. .venv/bin/python -m unittest -v tests.test_p6_remediation`（backend 目录） | **PASS：4/4（19.231s）**：破洞预览 candidate→确认缓存发布、边界边 4→0；减面 5504→3026 三角面且不改 latest；权重笔刷 361 顶点变化、未绑定 0、最大影响 ≤4、未命中失败不新增版本；收剑 socket switch 固定辅助骨 + Godot + Blender 重导入 | `backend/tests/test_p6_remediation.py` |
| P6 真 Chrome 端到端专项 | `PYTHONPATH=... python apps/warfire_asset_studio/tests/p6_remediation_ui.py` | **PASS：P6_REMEDIATION_UI_OK**：多选 2 GLB 真实批量上传；减面候选/发布；权重笔刷落笔→撤销→重做→预览→发布并播放测试动作；收剑候选/发布且辅助骨进入 manifest；2 图自动归并、拆出/合并；Canvas 拼版 4 切片确认前后上传差异；四窗 4 个真实 WebGL；**74 帧样本 16.7ms/60fps**；浏览器错误 0 | `build/warfire_asset_studio_ui/p6_remediation/` 6 张截图；`build/warfire_asset_studio_ui/p6_compare_probe.json` |
| 完整 UI 冒烟（最终） | `PYTHONPATH=... python apps/warfire_asset_studio/tests/ui_smoke.py` | **PASS：UI_SMOKE_OK**；6 资产卡片、18 张截图、浏览器错误 0 | `build/warfire_asset_studio_ui/screens/` |
| 480px/整改专项（最终） | `PYTHONPATH=... python apps/warfire_asset_studio/tests/frontend_remediation_ui.py` | **PASS：FRONTEND_REMEDIATION_UI_OK**；480px 下 13 路由、生命周期循环 45/45 最终 0、音频 1/1、blob 2 活跃、浏览器错误 0 | `build/warfire_asset_studio_ui/remediation/` |
| 5 标签性能/统一内存探针（最终） | `PYTHONPATH=... python apps/warfire_asset_studio/tests/memory_probe.py` | **PASS：MEMORY_PROBE_OK**；Apple M5 `Mac17,3`/24GB；5 标签×20 次：JS 堆 10,115,308→10,628,424 bytes（+513,116），Chrome 进程组 RSS 1164.59→1176.47 MB（+11.88 MB，共享页可能重复计），后端 RSS 66.34→66.36 MB，切换平均 28.56ms/最大 208.32ms；循环 61/61 最终 0、音频 0/0、blob 5/5、过期模型释放 135、浏览器错误 0 | `build/warfire_asset_studio_ui/memory_probe.json` |
| Release 构建与安装（最终） | `PATH=... scripts/build_app.sh release`；`scripts/install_app.sh "$HOME/Applications" --no-build`；安装副本 backend import | **PASS**：64.15 MiB / 磁盘 71M；ad-hoc 内部签名 `com.warfire.assetstudio`；已重装 `~/Applications/Warfire Asset Studio.app`；安装副本含 `mesh_repair.py`/`edit_weights.py`，可导入 `MESH_REPAIR_ALGORITHM`/`WEIGHT_EDIT_ALGORITHM` 且 API JOB_TYPES 含 `mesh_repair`；临时工作区真实启动最终 `.app` 1.45s 内确认 `was.sqlite3` 初始化并清理进程（`FINAL_APP_LAUNCH_OK`，未开付费闸门） | 本次输出；`stat`；`INSTALLED_BACKEND_IMPORT_OK` |
| Tauri Rust（最终） | `PATH=... cargo test --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml` | **PASS：3/3**（repo root、bundled layout、CSPRNG 64 hex） | 本次运行输出 |
| 文档链接/差异/密钥扫描（最终） | `python3 tools/check_docs_links.py`；`git diff --check`；定向扫描 Ark key/远端凭据与 `.supervision/` 修改 | **PASS**：`DOC_LINKS_OK files=127 links=819 images=1`；无空白错误；Ark key 与远端 MySQL 凭据模式均 0 命中；未修改 `.supervision/` | 本次命令输出 |

## 明确未执行 / 待独立复验（最终追加）

- 未发起任何真实 Ark/fal 计费请求（开发与自动测试约束）；真实 `data:` 上传兼容性仍需用户主动发起单件。
- 未进行 Tauri 桌面窗口逐按钮人工验收、`WKWebView` 原生目录选择器人工验收；本轮 UI 为真实 Chrome + 同一套 FastAPI/Blender/Godot 构建链路。
- 未验收正式四足/战象/战车/机械复杂美术 GLB 与人工美术审批；开发夹具 `formal_gameplay_asset=false`。
- 未测按 GPU 隔离的显存分配（Chrome 沙箱不提供）、长时间浸泡、Retina 2× 全页压力；已记录 Apple Silicon 24GB 统一内存、进程组 RSS、JS 堆、切换延迟与四窗 60fps。
- `.supervision/ISSUES.md` 中 WAS-001–018 仍全部 OPEN，等待监督者独立复验，开发方未自行关闭，未修改 `.supervision/`。


## SUP2-01/02/09 打包与运行态安全整改实测（2026-12-26，待独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 自包含 release 构建 | `apps/warfire_asset_studio/scripts/build_app.sh release` | **PASS**：强制 `npm ci` + `cargo tauri build ... --locked`；干净载荷 76M→bundle 约 82.16 MiB / 磁盘 87M；无 `.venv`/`pyvenv.cfg`/`.DS_Store`/`__pycache__`/`test_*.py`（最终清理补丁后为 1733 files） | 本次构建输出；`WAS_PAYLOAD_READY`、`WAS_BUNDLE_FINALIZED packages=514` |
| Mach-O 自包含与迁移启动 | `package_verify.py "$APP" --smoke` | **PASS**：`WAS_BUNDLE_VERIFY_OK files=1733 macho=98 symlinks=0 sbom_packages=514 bytes=86984215`；将载荷复制到全新路径以最小环境启动真实后端，`WAS_READY`/health=200，`DYLD_PRINT_LIBRARIES` 无 `/opt/homebrew`/`/usr/local` 外部库，进程组退出后无残留 | 本次命令输出 |
| 逐层签名与严格验签 | `package_sign.py "$APP"`；`codesign --verify --deep --strict --verbose=2 "$APP"` | **PASS**：`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`（移除 Pillow 构建机 `/Users/runner/...` 未使用 LC_RPATH）；签名 valid on disk / satisfies Designated Requirement；`com.warfire.assetstudio` ad-hoc | 本次命令输出；`codesign -dv --verbose=4` |
| 安装与回滚 staging（临时目标） | `scripts/install_app.sh <build/package_install_probe> --no-build` 连续两次 | **PASS**：源包、staging、目标副本均严格验签；第二次安装保留 `Warfire Asset Studio.app.previous`（87M），无 `.Warfire Asset Studio.install.*`/staging 残片；`package_cleanup.py --installed --verify-none` 0 残留 | 本次命令输出；临时目标随后清理 |
| 旧 sidecar 安全清理 | 独立 workspace 后端 + 无关 Python 进程；PPID=1 orphan（未传 `WAS_PARENT_PID`） | **PASS**：`--workspace` 只终止目标后端 PID，decoy Python 存活；`--orphans` dry-run 命中 PPID=1 后端，清理后目标退出、decoy 仍存活、`--verify-none` residual=0；输出不打印命令行/令牌 | 本次命令输出；不写入仓库的临时探针 |
| Rust sidecar 逻辑 | `cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml --lib sidecar::tests` | **PASS 8/8**：bundle 布局、CSPRNG、env 白名单排除 `VITE_*`/无关变量且保留显式凭据给主进程、argv 无 token、日志脱敏、0600 注册文件无 token、`WAS_PARENT_PID`、进程组 TERM/KILL | 本次命令输出 |
| 安装失败回滚故障注入 | 临时目标先安装一版，再以包装 Python 注入最终副本 `package_verify` 失败（exit 97） | **PASS**：安装返回非零并输出“恢复上一版本”；目标 `Info.plist` inode 前后一致（旧版本原位恢复），旧 App 严格签名仍通过，无 staging/隐藏残片 | 本次命令输出 |
| 父进程死亡监视 | 用 pinned standalone 运行时启动后端并传 `WAS_PARENT_PID`，启动器退出后等待 2s | **PASS**：backend 检测父进程变化并自行退出，`ps -p <pid>` 为空；与 sidecar 的 TERM/KILL 和安装清理形成双层回收 | 本次命令输出 |
| 文档/脚本边界 | `grep -R launchctl` 定向复核；`git diff --check` | README 不再建议 `launchctl setenv ARK_API_KEY`；未修改 backend/frontend/`.supervision/`；主代理负责最终后端 61+ 与 Tauri 原生窗口人工验收 | 见相关文件 |

**未执行/待主代理收口**：最终安装到 `~/Applications` 与最终 release 重装由主代理在隔离快照统一执行；真实 Ark/fal 付费调用、正式复杂资产人工审核、完整 Tauri 窗口人工点击不在本次打包整改范围。SUP2-01/02/09 仍为待监督独立复验，开发方未关闭。

## 前端多标签/竞态/P4 确认/A11y 回归实测（2026-12-26，待独立复验）

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 前端构建 | `PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" npm --prefix apps/warfire_asset_studio/frontend run build` | **PASS**：vue-tsc + Vite production build；仅既有 `GlbViewer` 690.03KB >500KB chunk 警告 | 本次命令输出 |
| UI smoke | `... python apps/warfire_asset_studio/tests/ui_smoke.py` | **PASS：UI_SMOKE_OK**，18 张截图，浏览器错误 0 | `build/warfire_asset_studio_ui/screens/` |
| 前端整改专项（扩展） | `... python apps/warfire_asset_studio/tests/frontend_remediation_ui.py` | **PASS：FRONTEND_REMEDIATION_UI_OK**，480px 13 路由；新增多资产 Equipment 草稿隔离、背景 GLB 不重复请求、Equipment 慢 apply/重复提交拦截、Inspect 失败不弹成功、Animation timeline 失败清旧数据与卸载后音频 fetch 竞态、TeamColor version/失败保留 dirty/Ctrl+Z 输入框、blob lease；浏览器错误 0 | 本次输出（生命周期 `activeRenderLoops=0`, `blobUrlsCreated=4`, `activeBlobUrls=2`） |
| P6 干净隔离复跑 ×2 | 连续两次 `... python apps/warfire_asset_studio/tests/p6_remediation_ui.py`（每次全新临时 workspace/chrome profile） | **PASS 2/2：P6_REMEDIATION_UI_OK**；日期/资产卡等待改为 `data-store-ready` + 真实卡片；默认 simulated 确认弹窗与 live_gate 文案；批量导入/修复候选/权重/收剑/拼版/Compare 四窗与离屏暂停/Generation 卸载后引用图 URL 不泄漏；0 浏览器错误 | `build/warfire_asset_studio_ui/p6_remediation/` |
| 多标签内存/生命周期（顺序） | 独立顺序执行两次 `python apps/warfire_asset_studio/tests/memory_probe.py` | **PASS 2/2：MEMORY_PROBE_OK**；5 tabs×20 switches；最后一次 JS heap 增长 335,168 bytes（max 同）；RAF starts/stops 61/61、active 0；audio 0/0；blobUrlsCreated=5、activeBlobUrls=5（≤8）；browser errors 0 | `build/warfire_asset_studio_ui/memory_probe.json` |
| 新增回归覆盖 | `frontend_remediation_ui.py` / `p6_remediation_ui.py` | 覆盖：多资产 tag guard 唯一 key、慢 Equipment apply、失败 Inspect、timeline 失败清空、音频 await 后失活不播放、TeamColor reload/save 失败保留像素与 dirty、Ctrl+Z 输入框排除、Compare 离屏暂停恢复、Generation 引用图 fetch 卸载后不创建 Object URL、P4 simulated 确认默认与 gate reason、P6 启动卡可见等待 | 本次测试脚本输出版本 |

**待独立复验/主代理收口**：`App.vue` 仍为 `KeepAlive :max="8"`，超过 8 个未保存资产标签会被 LRU 淘汰（本代理不得修改 `App.vue`）；建议改为不设上限或至少 `Math.max(24, store.openAssetIds.length + 8)`。多标签 `.tabsbar` 在 480px 出现的横向溢出由 App/styles owner 收口。监督问题均未由开发方关闭。


## 第二轮监督整改最终隔离复验（2026-12-26，开发自测，待监督独立复验）

> 隔离副本：`/tmp/was_round2_isolated_20261226_a`。从当前工作树复制 `apps/`（排除 `node_modules/target/.venv/build`）、`WarfireAssetStudio/`、`tools/`、`docs/`；在副本内新建 CPython 3.13.16 虚拟环境并 `pip install -r backend/requirements.lock`，执行 `npm --prefix frontend ci --no-audit --no-fund`。下列均为该副本中的真实输出（主工作区另行构建/安装最终包）。

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 后端全量 | `apps/warfire_asset_studio/scripts/run_tests.sh`（隔离副本） | **PASS：Ran 85 tests in 172.150s, OK**；含 P2 7、P3 4、P4 11、P5 7、P6 4、Round2 核心 13、监督回归等；最终隔离重跑曾暴露 `job_events(job_id, seq)` 并发 UNIQUE，修复后全绿 | `/tmp/was_iso_run_tests_final3.log` |
| 并发事件序号回归 | `test_round2_core...test_concurrent_job_event_appends_allocate_unique_sequences`（24 线程）+ `test_p2_batch...test_failed_row_retry_reuses_published_rig_without_duplicates` | **PASS**：`append_event`/`recover_interrupted_jobs` 均在 `BEGIN IMMEDIATE` 内分配 `MAX(seq)+1`；24 并发事件得到唯一连续 seq 1..24；P2 重试复用已发布 rig 无重复 | `/tmp/was_iso_run_tests_final3.log` |
| Sidecar 清理边界回归 | `test_round2_core...test_package_cleanup_matches_only_warfire_backend_python`（合成进程表；不改真实系统进程） | **PASS**：仅匹配 Python + `-m warfire_asset_studio`/`__main__.py`；普通 Python、`zsh -c`、其它 `-m`、`rg` 均不匹配；PPID=1、安装包内后端、注册表父进程已消失的 orphan 被选中；`--installed` 与帮助语义一致纳入 dead-parent orphan；`run_tests.sh` 85/85 | `/tmp/was_iso_run_tests_final3.log` |
| Sidecar 清理真实进程探针 | 临时 workspace 启动隔离 `python -m warfire_asset_studio --workspace ...` 后端 + 无关 decoy Python；依次执行 `package_cleanup.py --workspace ... --verify-none`、`--workspace ...`、`--all`、`--all --verify-none` | **PASS**：`--verify-none` 检出目标后端返回 rc=1 且不杀进程；`--workspace` 终止目标后端（rc=0）并确认 workspace 无残留，decoy Python 始终存活；`--all` 仅终止第二个目标后端（rc=0），decoy 仍存活；最终 `--all --verify-none` 输出 found=0/residual=0 | `/tmp/was_cleanup_live_probe.log` |
| 前端 typecheck/build | 同上（副本 venv/node） | **PASS**：`vue-tsc --noEmit && vite build`，Vite built in ~936ms；仅既有 GlbViewer 690.03KB >500KB chunk 警告 | `/tmp/was_iso_run_tests_final3.log` |
| Rust / Tauri | `cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml` | **PASS 8/8**（sidecar 环境白名单、token 不落 argv/日志、bundle 路径、CSPRNG、进程组终止等） | `/tmp/was_iso_cargo_test.log` |
| 监督定向/对抗探针 | `.supervision/tests/{round2_targeted_regressions,round2_delivery_consistency_probe,round2_p4_p5_scope_probe,adversarial_equipment_merge,adversarial_publish_recovery,adversarial_state_machine,security_probe,adversarial_backend}.py --repo <repo>`（最终 `db.py` 事件写锁修复后复跑） | **8/8 PASS**：socket dependence 两 key 不同；材质 index=99 结构化拒绝；语义损坏 manifest blocked/manifest_corrupt；指针写入失败后 DB/pointer 均 v0002 无分裂；fal `fal_transport_incomplete=false`；非法骑手动作 409 `rider_action_unavailable`；状态机/装备合并/发布恢复/安全/后端对抗全通过 | `/tmp/was_supervision_final2/*.out` |
| UI smoke | `python tests/ui_smoke.py`（副本；导航修复后复跑） | **PASS：UI_SMOKE_OK**，18 张截图，浏览器错误 0 | `/tmp/was_iso_final_ui_smoke.log`；副本 `build/warfire_asset_studio_ui/screens/` |
| frontend remediation ×3 | `python tests/frontend_remediation_ui.py`（修复 `App.vue` 导航竞态后：隔离副本 2 次 + 主工作区 1 次） | **PASS 3/3：FRONTEND_REMEDIATION_UI_OK**，480px 13 路由；渲染循环 77/77 最终 0，音频 1/1 最终 0，blobUrls 3 活跃，浏览器错误 0；含新增 >8 缓存视图压力后 rig Equipment 未保存草稿保持反例 | `/tmp/was_iso1_remediation.log`、`/tmp/was_iso2_remediation.log`、`/tmp/was_main1_remediation.log` |
| P6 remediation ×2 | 连续两次 `python tests/p6_remediation_ui.py`（每次全新 workspace/chrome profile；导航修复后最终复跑） | **PASS 2/2：P6_REMEDIATION_UI_OK**；各 6 张截图、0 浏览器错误；首次隔离复跑发现拆并组中间态等待竞态后，将测试等待谓词改为最终 API 1/1、2/0 与 UI 空闲（非 sleep），复跑两次均通过 | `/tmp/was_iso_final_p6_1.log`、`/tmp/was_iso_final_p6_2.log`；副本 `build/.../p6_remediation/` |
| memory probe | `python tests/memory_probe.py`（副本；导航修复后复跑） | **PASS：MEMORY_PROBE_OK**；5 标签×20 切换，JS 堆 10,179,476→10,512,344（+332,868 bytes，max 同），Chrome RSS 1165.42→1170.06 MB，后端 66.83→66.84 MB，切换平均 13.51ms/最大 24.22ms，RAF 61/61 最终 0，音频 0/0，blobUrlsCreated=5/active=5，浏览器错误 0 | `/tmp/was_iso_final_memory.log`；副本 `build/warfire_asset_studio_ui/memory_probe.json` |
| performance probe | `python tests/performance_probe.py`（副本） | **PASS**：backend startup 0.210s，import+inspect 0.035s，rig 4.725s，actions 5.052s，8 方向×12 帧×2 通道渲染 15.667s，双人战车 compose 3.269s，峰值 RSS 80.2MB | `/tmp/was_iso_performance_probe_final.log` |
| a11y_ui | `python tests/a11y_ui.py`（副本；正式入库，导航修复后复跑） | **PASS：A11Y_UI_OK**；浅色对比 5.06–6.52:1，overlay 焦点陷阱/inert/恢复、F/Space/`?`/Esc 输入框排除、Toast 不遮挡 drawer/help、任务行资产图标+键盘+ARIA、语义 tab 合法，浏览器错误 0 | `/tmp/was_iso_final_a11y.log`；副本 `build/warfire_asset_studio_ui/a11y/report.json` |
| 隔离副本 Release 构建 | `scripts/build_app.sh release`（副本） | **PASS**：82.18 MiB / 磁盘 87M；`WAS_BUNDLE_FINALIZED packages=514`、`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`、`WAS_BUNDLE_VERIFY_OK files=1733 macho=98 symlinks=0 sbom_packages=514 bytes=87003684`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid、cleanup residual=0 | `/tmp/was_iso_build_final2.log` |
| 隔离副本安装/验签 | `scripts/install_app.sh <iso>/installed_apps_final2 --no-build`；安装后 `codesign --verify --deep --strict`、`package_verify --smoke`、`package_cleanup --all --verify-none` | **PASS**：staging→原子安装、最终副本签名/自包含/迁移启动通过；`--all --verify-none` found=0 residual=0 | `/tmp/was_iso_install_final2.log` |
| 主工作区最终构建与安装 | `scripts/build_app.sh release`；`scripts/install_app.sh "$HOME/Applications" --no-build`；安装后 `codesign`/`package_verify --smoke`/`package_cleanup --all --verify-none` | **PASS**：82.18 MiB / 87M；`WAS_BUNDLE_VERIFY_OK files=1733 macho=98 sbom_packages=514 bytes=87003870`；已安装 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`；安装副本验签/冒烟通过；无 `.venv/pyvenv.cfg/tests/test_*.py/__pycache__/*.pyc/.DS_Store`；`otool -L` 无 `/opt/homebrew`/`/usr/local`；包内含 `SBOM.spdx.json`、`PACKAGE_MANIFEST.json`、`THIRD_PARTY_NOTICES.md`、`package-locks/{package_runtime_lock.json,package-lock.json,Cargo.lock}`、licenses；cleanup found=0 residual=0 | 本次命令输出；`~/Applications/Warfire Asset Studio.app` |
| 遗留进程/端口核验 | `package_cleanup.py --all --verify-none` + `ps`/`lsof` 核验 | **PASS**：无 Python `warfire_asset_studio` 进程、无 PPID=1 Python 遗留；端口 63993/64269/63272/8771/8773/8775/8793/8797 均无监听；cleanup 输出 `found=0 terminated=0 residual=0 verify=ok` | 本次命令输出 |
| 文档与边界校验 | `python3 tools/check_docs_links.py`；`git diff --check`；定向敏感扫描（远端数据库/JDBC/密钥赋值）；`find .supervision -type f -newermt ...` | **PASS**：`DOC_LINKS_OK files=129 links=821 images=1`；`DIFF_CHECK_RC=0`；未命中 `39.108.221.29`/`yami_bbc_dev`/`jdbc:mysql://` 或明文 ARK/FAL/was 生产密钥（仅本地开发令牌脚本与 Rust 测试假值）；`.supervision/` 无本轮修改；未 commit/push | 本次命令输出 |

**未执行/待独立复验**：真实 Ark/fal 付费单件调用、正式复杂 GLB/人工美术审核、Tauri 原生桌面窗口人工逐项验收、长时间内存浸泡/Retina 2× 压力与 GPU 独立显存；所有 WAS/SUP2 监督问题仍 OPEN，等待监督者独立复验，未修改 `.supervision/`，未 commit/push。此前章节中的 61 项/64.15 MiB/KeepAlive max=8 等为第一轮历史结果，已被本节取代。


## 第三轮监督整改最终隔离复验（2026-12-26，开发自测历史证据）

> 隔离副本：`/tmp/was_round3_isolated_20261226_a`。从当前工作树复制 `apps/`、`WarfireAssetStudio/`、`tools/`、`docs/`（排除 node_modules/target/.venv/build），副本内新建 CPython 3.13.16 venv、安装 `requirements.lock`，在 `frontend/` 目录执行 `npm ci`。下列为真实命令输出；所有 R3 问题仍 OPEN。

| 范围 | 命令 / 场景 | 实际结果 | 证据 |
|---|---|---|---|
| 后端全量 | `apps/warfire_asset_studio/scripts/run_tests.sh`（隔离副本） | **Ran 100 tests in 198.737s, OK**；P1 9/P2 7/P3 6/P4 12/P5 11/P6 4/Round2 13/Round3 8/Supervision 29/Tool 1 | `/tmp/was_r3_iso_run_tests.log` |
| 前端构建 | 同上 | **PASS**：vue-tsc + Vite built in **962ms**（既有 GlbViewer >500KB chunk warning） | `/tmp/was_r3_iso_run_tests.log` |
| Rust/Tauri | `cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml` | **PASS 8/8** | `/tmp/was_r3_iso_cargo.log` |
| 监督探针 9 项 | `.supervision/tests/{round2_targeted_regressions,round2_delivery_consistency_probe,round2_p4_p5_scope_probe,adversarial_equipment_merge,adversarial_publish_recovery,adversarial_state_machine,security_probe,adversarial_backend,round3_render_cache_bypass_probe}.py --repo <iso>` | **9/9 PASS**（含 render cache bypass 重渲染） | `/tmp/was_r3_supervision_final/*.out` |
| Cargo SBOM 许可 | `package_sbom_licenses.py`（隔离副本，`cargo fetch --locked` 后） | **16/16 PASS**；`real_cache_coverage resolved=377 total=377 missing=0`；SBOM expected=514；生成 613 个许可文件 + 36 个 metadata 记录；NOASSERTION/空 rust/缺 crate 等均拒绝 | `/tmp/was_r3_iso_sbom.log` |
| 安装回滚故障注入 | `package_install_rollback.py`（隔离副本临时目标） | **7/7 PASS**：ditto/staging codesign/staging verify/rename/final codesign/final verify 均保留旧 App 字节/签名/路径；成功安装保留 `.previous`、无 staging 残留 | `/tmp/was_r3_iso_install_test.log` |
| UI smoke | `tests/ui_smoke.py`（副本） | **UI_SMOKE_OK**：18 张截图，0 浏览器错误 | `/tmp/was_r3_iso_ui_smoke.log` |
| frontend remediation | `tests/frontend_remediation_ui.py`（副本） | **FRONTEND_REMEDIATION_UI_OK**：480px 13 路由；pre-reload 渲染循环 93/93 最终 0；音频 1/1；blob 3 活跃；blobLeasesReleased=44；disposedModels=35；compare_perf_paused_keyboard=true；Settings recheck 500 不报成功；0 错误 | `/tmp/was_r3_iso_frontend_remediation.log` |
| Generation 专项 | `tests/generation_ui_regression.py`（副本） | **GENERATION_UI_REGRESSION_OK**：5 张截图；providers/groups 初始化门禁、上传无部分组、拆并期间控件锁定/绕锁拒绝、created_model_id=ark_hyper3d，0 错误 | `/tmp/was_r3_iso_generation_regression.log` |
| P6 remediation ×4 | 连续四次 `tests/p6_remediation_ui.py`（副本，各自全新 workspace/chrome profile，输出到 `p6_remediation_round3/run1..4`） | **4/4 PASS：P6_REMEDIATION_UI_OK**；每次 6 张截图、0 错误；`footman` refs=2，最终 `footman 拆分` refs=0；修复/权重/收剑/拼版/四窗全部通过 | `/tmp/was_r3_iso_p6_{1,2,3,4}.log`；副本 `build/warfire_asset_studio_ui/p6_remediation_round3/run*/` |
| a11y | `tests/a11y_ui.py`（副本） | **A11Y_UI_OK**：对比度、焦点陷阱/inert/恢复、快捷键、Toast 焦点恢复、移动抽屉 48px 命中、Compare 键盘、任务行/语义 tab 全部通过，0 错误 | `/tmp/was_r3_iso_a11y.log` |
| memory probe | `tests/memory_probe.py`（副本） | **MEMORY_PROBE_OK**：5 标签×20；JS 堆 10,252,536→10,565,608（+313,072 B，max 316,204）；Chrome RSS 1163.72→1168.03 MB，后端 67.14→67.16 MB；切换平均 12.71ms/max 22.06ms；RAF 65/65 最终 0；音频 0/0；blob 5/5；0 错误 | `/tmp/was_r3_iso_memory.log`；副本 memory_probe.json |
| performance probe | `tests/performance_probe.py`（副本） | **PASS**：startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 15.363s、compose 3.397s、峰值 RSS 80.6MB；四状态 passed | `/tmp/was_r3_iso_performance.log` |
| 隔离 Release 构建/安装 | `scripts/build_app.sh release` + `install_app.sh <iso>/installed_apps_round3 --no-build` | **PASS**：85.16 MiB/92M；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_BUNDLE_VERIFY_OK files=2382 macho=98 sbom_packages=514 bytes=90271920`；`WAS_RELOCATED_SMOKE_OK`；严格 codesign；安装副本验签/cleanup found=0 | `/tmp/was_r3_iso_build2.log`、`/tmp/was_r3_iso_install.log` |
| 主工作区最终构建/安装 | `scripts/build_app.sh release` + `install_app.sh "$HOME/Applications" --no-build` | **PASS**：85.16 MiB/92M；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_BUNDLE_VERIFY_OK files=2382 macho=98 sbom_packages=514 bytes=90272106`；严格 codesign/迁移启动/安装/cleanup 均通过；`.previous` 保留 | `/tmp/was_r3_main_build.log`、`/tmp/was_r3_main_install.log` |
| R3-01 源码/包同步工具 | `python3 tests/package_source_sync.py --self-test` | **4/4 PASS**：匹配可通过，安装文件篡改、Release 缺文件、安装额外文件均被拒绝 | 本次输出 |
| R3-01 哈希逐文件比对 | `tests/package_source_sync.py`（主工作区 + 隔离副本；worktree vs Release vs installed backend package） | 两套环境均 **30/30 文件**，missing=[] extra=[] mismatch=[]；`generation.py` 均为 `402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5` | 本次输出 |
| 进程/端口/签名 | `package_cleanup.py --all --verify-none`；`codesign --verify --deep --strict`；`lsof`；`ps` | cleanup found=0 residual=0；安装/目标签名 valid；目标端口 63993/64269/63272/8771/8773/8775/8793/8797 无监听；无 PPID=1 Python | 本次输出 |
| 最终收尾复核 | `tools/check_docs_links.py`；`git diff --check`；变更文件定向敏感信息扫描；`package_source_sync.py --self-test` 与主/隔离比对；Release+安装副本 `codesign --verify --deep --strict`；安装副本 `package_verify.py --smoke`；`package_sbom_licenses.py`；`package_cleanup.py --all --verify-none`；`lsof`/`ps` | `DOC_LINKS_OK files=129 links=821 images=1`；`DIFF_CHECK_RC=0`；`SENSITIVE_SCAN_OK changed=151`（`db_url=0`/`db_name=0`/非测试 `credential_literal=0`）；同步自测 **4/4** 且主/隔离均 **30/30** 匹配；两处签名 valid on disk + satisfies Designated Requirement；`WAS_BUNDLE_VERIFY_OK files=2382 macho=98 sbom_packages=514 bytes=90272106` + `WAS_RELOCATED_SMOKE_OK`；SBOM 许可 **16/16**；cleanup found=0 residual=0；目标端口无监听、无 PPID=1 Python、无 staging 残留；`.previous` 保留；`.supervision/` 未修改；未 commit/push | 本次输出 |


### 主工作区最终复核（2026-12-26，开发自测，仍非监督签收）

| 范围 | 命令 | 实际结果 | 证据 |
|---|---|---|---|
| 当前工作树全量 | `apps/warfire_asset_studio/scripts/run_tests.sh` | **Ran 100 tests in 201.097s, OK**；Vue typecheck + Vite production build **953ms**，0 失败（仅既有 GlbViewer 690.06 kB chunk warning） | `/tmp` 会话输出；本次复跑 |
| 当前工作树监督探针 | `.supervision/tests/{round2_targeted_regressions,round2_delivery_consistency_probe,round2_p4_p5_scope_probe,adversarial_equipment_merge,adversarial_publish_recovery,adversarial_state_machine,security_probe,adversarial_backend,round3_render_cache_bypass_probe}.py --repo <repo>` | **9/9 PASS**（含 R3-03 缓存篡改后拒绝命中并重渲染） | `/tmp/was_r3_recheck_20261226_141055/*.out` |
| 源码/包同步 | `python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test` + 主/隔离三方比对 | 自测 **4/4**；主工作区/隔离副本均 **30/30** SHA-256 匹配 | 本次输出 |

**未执行边界**：真实 Ark/fal 付费调用、正式复杂 GLB/人工美术审核、Tauri 原生桌面窗口逐项人工体验、长时间浸泡/Retina 2×/GPU 独立显存仍未执行。第三轮交付时点的 R3-01/02/03 后续由监督者第四轮独立复验关闭；其余残余转入 R4-01～R4-06 非阻断 S2/S3 加固项。此前第二轮章节的 85 tests/332,868B/82.18MiB 等为历史结果。

### 监督者第四轮独立复验（2026-12-26 16:59 冻结，非开发方自测）

- 监督者报告 `.supervision/ROUND4_REPORT.md` / `ROUND4_ISSUES.md`：核心内部 V1.0 主流程验收通过、未发现剩余 S0/S1；R3-01、R3-02、R3-03 已关闭。
- 独立实测：后端 100/100（204.007s）+ 前端 typecheck/build；Rust 8/8；9 组对抗/回归探针全通过；UI smoke 18 图、Generation 5 图、P6 remediation 连续 4/4（每次 6 图）；a11y、memory（堆 +314,900 B、rAF 66/66 最终 0）、performance（render 15.295s、峰值 RSS 80.6MB）、`package_verify --smoke`、源码/包同步 30/30 与无孤儿进程均通过。
- R4-01～R4-06 为渲染缓存内容完整性、安装器非事务窗口、P3 并发/交换、发布/P5 崩溃窗口、前端异步残余与交付许可/包卫生方面的非阻断 S2/S3，当前未宣称已修复。
