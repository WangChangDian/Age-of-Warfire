# 第十一轮收尾批次 6.1 证据：校正实际应用、retry 门禁与候选时间轴隔离

> **状态更新（批次 6.2 / 监督复验后）**：R11-B6-01、R11-B6-02 已由监督独立复验通过并关闭；R11-B6-03-R2 候选时间轴隔离通过；R11-B6-03-R1 的 missing/stale/blocked/action_unsupported 通过，但 retry 对已被新 latest 取代的 frozen source_version 仍绕过 source_version_superseded，已由批次 6.2 修复（retry_precondition 将 retarget_preview 纳入受门禁写任务，顺序 busy→latest/source_version_superseded→retarget_preview_precondition，superseded 409 且 attempt/state 不变、无 v0003）。**最新证据见 `docs/warfire_asset_studio/evidence/round11_batch6_2/README.md`；R11-B6-03 仍为整改中 / 待监督独立复验，批次 6 不关闭。** 本文件其余内容为 6.1 当时自测记录。

- 状态：**R11-B6-01 / R11-B6-02 / R11-B6-03 仍为“整改中 / 待监督独立复验”；批次 6 不关闭，未进入批次 7。** 本目录只记录开发侧 6.1 整改自测，不自行关闭监督问题。
- 基线：worktree /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0、分支 was-final-audit-batch0、HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976；保留批次 0～5.1 与批次 6 全部未提交改动；未 commit/push、未改 .supervision/、未改用户原始 GLB。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、Python 3.13、真实 headless Chrome。
- 本轮复核依据：.supervision/ROUND11_BATCH6_REVIEW.md、.supervision/HANDOFF_ROUND11_BATCH6_1.md、.supervision/evidence/round11_batch6_review/。

## 1. 三项阻断的根因与修复

### 1.1 R11-B6-01-R1 / R11-B6-02-R1：身高/接地校正未作用到预览（阻断）

- **根因**：bake_retarget_preview() 只对新片段做静姿轴共轭的旋转轨道；height_scale、ground_offset、root_yaw 只写进报告与 UI，没有进入 GLB 场景图或片段求值；_motion_metrics() 仍按未校正源骨架计算；_mesh_y_bounds() 只读 accessor 局部 min/max，不反映节点变换。
- **修复**：
  - skeleton_retarget.py 在候选 GLB 末尾追加校正根节点 **WAS_RetargetCorrection**（node_index=54，不改动原 nodes[0..53] 前缀）：scale=[0.947368, 0.947368, 0.947368]、translation=[0, height_scale·ground_offset, 0]（本模型为 0）、root_yaw 非零时追加绕 Y 的校正四元数；场景根 scenes[0].nodes 改为 [54]，wrapper children=[53]（原 SmartRigArmature）。
  - 每个 was_retarget_* 片段追加对 wrapper 的显式 **translation / scale** 常量通道（root_yaw 非零时再加 rotation），使片段求值与场景校正节点一致；原 Running/Walking 不追加任何通道（JSON 哈希不变）。
  - _mesh_y_bounds() 改为**世界空间**：把每个 mesh 实例的 POSITION accessor min/max 经其节点世界矩阵变换后汇总（源 GLB 无 wrapper 时结果不变=1.9m；候选=1.799999m）。
  - _motion_metrics() 改为在**校正后的预览骨架**上做 FK：idle 最大关节位移 0.018111m（源 0.019117×0.947368）、walk 0.349640m（源 0.369065×0.947368）、最大非根旋转 2.5°/25.0° 不变、gait_counter_phase_z=true、walk 最低趾关节 −0.001611m（占位无脚 IK）。
  - applied_correction 记录 wrapper、scale、translation、rotation、channel_paths、measured（preview_mesh_min_y=-0.0、max_y=1.799999、preview_height_m=1.799999、preview_hips_world_y_m=0.907030）；validate_preview_metrics() 新增 correction_applied / preview_height_matches_declared_scaled_height / preview_hips_matches_declared_scaled_hip_height 门禁（高度 ±0.01m、髋高 ±0.005m、scale/ground_offset 与声明一致），任一不符 fail-closed。
  - godot_verify.py（verify.gd）新增真实世界空间几何读数：skeleton_global_scale、hips_global_rest_y_m（支持 hips / mixamorig:Hips / 名称以 hips 结尾的骨骼，记录 hips_bone_name）、skinned_mesh_world_height_m（skinned MeshInstance3D 世界 AABB 高度）。pipeline 强制校验：skeleton_global_scale≈height_scale（0.947368±0.005）、skinned_mesh_world_height_m≈scaled_height（1.8±0.01）、hips_global_rest_y_m≈scaled_hip_height（0.907031±0.005），否则拒绝发布候选。
  - verify_original_preserved() 改为对 nodes/meshes/skins/images/textures/materials 做**前缀保持**校验（允许且仅允许追加 1 个 WAS_RetargetCorrection 节点），bufferViews/accessors 前缀与原始 BIN 字节仍逐字节一致；不存在多余片段。
  - manifest retarget 新增 correction_applied 与 godot_geometry；_manifest_matches_version() 对 retarget_preview 复用要求 correction_applied.applied=true 且 godot_geometry 存在；_retarget_public() 的 preview_versions 透出这两个字段；UI 候选卡片显示“校正已实际应用到候选根节点 WAS_RetargetCorrection：scale=0.947368；Godot 实测骨架缩放 0.947368、世界网格总高 1.799999m、hips 世界 Y 0.907031m”。
  - GlbViewer.vue 新增真实 Three.js 世界空间读数：modelWorldHeight（Box3.setFromObject 世界高度）、animationRootWorldY（根骨 getWorldPosition().y），供真实 Chrome 断言。
- **需要如实说明的语义**：原 Running/Walking 的 JSON/通道与原始 BIN 前缀逐字节保持不变；在候选 GLB 场景中它们与 was_retarget_* 同处 WAS_RetargetCorrection 之下，因此预览场景里播放原片段时角色同样是已校正的 1.8m 角色；原版本 v0001 仍为原始 1.9m 场景（未被修改）。mapping_sha256 保持 e6c200f78ac9fb97c62341e29ddb5720c240d5c446513929d2e370cfd612e814（映射分析/校正声明本身未变，仅把已声明校正真正落地）。

### 1.2 R11-B6-03-R1：retry_precondition 绕过 retarget 专用门禁（阻断）

- **根因**：batch.PRECONDITION_JOB_OPERATIONS 不含 retarget_preview，retry_precondition() 只对该集合调用 operation_precondition，未调用 retarget_preview_precondition()。
- **修复**：batch.retry_precondition() 在共享 busy（asset_version_busy）等检查之后、重新排队之前，对 job_type=="retarget_preview" 调用 retarget_preview_precondition(settings, asset_id, params, version_name=...)：
  - 非 ok 时直接返回该门禁结果（missing/stale/blocked/action_unsupported/source_not_skinned 及恢复建议）；
  - POST /api/jobs/{id}/retry 经 _raise_precondition 返回 **409** 并带 X-WAS-Precondition-Code，不调用 db.create_retry_job，因此不改 state/attempt、不新增 job、不启动 Blender/Godot；
  - 任务列表 _job_public 的 retry_precondition 同步显示同一阻断码；
  - 有效映射时返回 ok 并保留既有重试策略（重新排队、attempt+1、正常执行）。
  - retry_precondition 对 retarget_preview 未带 source_version 时默认使用 asset.latest_version（与 create_job 一致）。

### 1.3 R11-B6-03-R2：候选预览期间时间轴写入原版本（阻断）

- **根因**：AnimationView.vue 的 effectiveVersion 只切换 inspection/GLB；timelineKey()/loadTimeline()/saveTimeline() 仍绑定 version.value.version，候选打开时事件区仍可编辑保存；API PUT /timeline 也不校验 action 是否属于该版本。
- **修复**：
  - AnimationView.vue：candidatePreviewActive = Boolean(previewCandidateVersion)；候选激活时 timelineKey() 返回 candidate:<版本>|<clip> 专属键，loadTimeline() 不请求/不清空原版本时间轴而直接置空只读；saveTimeline()、addTimelineEvent()、deleteSelectedEvent() 均提前返回并提示“候选预览只读：未发布，退出候选后可编辑原动作”；事件区显示常驻提示（data-candidate-timeline-notice）；新增/字段/下拉/删除/保存按钮全部 disabled；.animation-page 增加 data-timeline-readonly 与 data-timeline-version（候选期间为空）；退出候选后恢复读写并重新加载所选原片段的事件。
  - api.py put_timeline：读取该版本 manifest/inspection（或 report）中的动画片段名；若该版本拥有动画片段且请求 action 不在其中（且 action!="static"）→ **409 timeline_action_not_found**，消息明确候选预览片段不会写入原版本；静态/无动画版本保持既有行为。
  - 既有 batch5 回归中“向无 idle 片段的 equip 版本直接写 idle 残留事件”的缓存隔离夹具改为直接写 DB 旧行（模拟历史遗留存储），保持同一缓存失效场景且不放宽 API 契约。

## 2. 监督探针等价复跑（副本置于 probes/，结果写入本目录）

- **correction_application_probe.py**（未改内容，等价复跑；PREVIEW=本目录 artifacts/retarget_preview_v0002.glb）：
  - 修复前（监督原结果）：preview_height=1.9、height_scale_actually_applied=1.0、preview_hips_y=0.957421、channels 仅 rotation，5 项检查全 false。
  - 修复后（correction_application_probe.json）：measured.source_height=1.9、preview_height=1.799999、height_scale_actually_applied=0.947368、preview_hips_y=0.907030、hips_y_change=−0.050391；preview mesh_y_bounds=[−3.94e-9, 1.799999]；generated_channel_paths：was_retarget_idle {rotation:3, translation:1, scale:1}、was_retarget_walk {rotation:4, translation:1, scale:1}；checks **6/6 全为 true**（preview_height_matches_declared_scaled_height、preview_scaled_from_source、preview_hips_scaled_to_declared、new_clips_have_scale_or_translation_channels 等）。
- **retarget_retry_gate_probe.py**（等价复跑）：direct_retarget_gate={ok:false, code:retarget_mapping_missing}；**shared_retry_precondition={ok:false, code:retarget_mapping_missing}**；**retry_api_status=409**；retry_created_job=false；jobs 1→1；retried_job_final={state:failed, attempt:1, error_code:retarget_mapping_missing}（attempt 1→1，不再被重新排队）。
- **candidate_timeline_target_probe.py**（等价复跑）：**original_version_put_status=409**；original_version_timeline={source:manifest_default, events:[]}；latest_version=v0001；versions=[v0001]（未写入任何 candidate_preview_event）。

## 3. 真实 Mac 探针（round11_batch6_retarget_probe.py → ROUND11_BATCH6_REAL_PROBE_OK）

- 映射/候选：52 骨 18/18 mapped、34 passthrough、mapping_sha256=e6c200f7…；候选 v0002 state=candidate、latest 仍 v0001、无 published pointer；manifest actions=[Running, Walking, was_retarget_idle, was_retarget_walk]。
- 新产物 artifacts/retarget_preview_v0002.glb：**4,771,132 bytes，SHA-256 8f754f11586741217680801da25b1887fd4d0e8d68fe3282769e12004a5677df**（源 4,766,444；原二进制前缀 SHA 前后同为 ef22a5ca43e556595dd197d31206a270713363d9a01b2262b227a95e781f61a5）。
- correction_applied：applied=true、wrapper_node=WAS_RetargetCorrection（index 54）、height_scale=0.947368、scale=[0.947368×3]、translation=[0,0,0]、rotation=[0,0,0,1]、root_yaw_deg=0.0、ground_offset_m=0.0、channel_paths=[translation, scale]；measured：preview_mesh_min_y=0.0、preview_mesh_max_y=1.799999、preview_height_m=1.799999、preview_hips_world_y_m=0.907030。
- godot_geometry（真实 Godot 4.8 导入求值）：skeleton_global_scale=0.947368025779724、hips_global_rest_y_m=0.907030522823334（hips_bone_name=mixamorig_Hips）、skinned_mesh_world_height_m=1.79999935626984。
- 真实 Godot 全片段形变/时长（rule v3）：Running 1.4152m/1920、Walking 0.7753m/1920、was_retarget_idle 0.0372747m/974、was_retarget_walk 0.6460m/1753，全部 passed；候选 GLB inspect_glb ok=true（bounds.height=1.799999）。
- 保留校验：original_clips_preserved、images_textures_materials_preserved、meshes_nodes_skins_preserved、nodes_prefix_preserved、appended_nodes=[WAS_RetargetCorrection]、appended_nodes_are_correction_only=true、buffer_views_prefix_preserved、accessors_prefix_preserved、original_buffer_bytes_preserved，unexpected_clips=[]。
- FK 指标（校正后）：was_retarget_idle max_joint_displacement=0.018111m（hand.L）/2.5°；was_retarget_walk max_joint_displacement=0.349640m（foot.L）/25.0°、gait_counter_phase_z=true、rest_lowest_joint_y=0.007031、min_lowest_joint_y=−0.001611、max_foot_lift=0.0。
- 负例缺前臂：blocked 16/18（forearm.L missing_role、hand.L parent_role_unmapped）、PUT mapping ok=false 不落记录、POST job 409 retarget_mapping_blocked、jobs_delta=0、versions 仅 v0001、原 Running/Walking 保留。
- 原始 52 骨 GLB SHA 前后一致（df7ccca1…b5655）。

## 4. 真实 Chrome UI（round11_batch6_retarget_ui.py → ROUND11_BATCH6_RETARGET_UI_OK，0 browser error）

- 正例：面板 18/18 → 保存映射 current → 预览 walk → 候选 v0002（预览候选未发布）→ Three.js 真实播放 was_retarget_walk（8 次采样时间 0.0999→0.3666→0.6165→0.8665→0.1331→…→0.8997 循环；lifecycle=running；animationNonRootRotationDeg>0.5）。
- **Three.js 世界空间实测**：viewer_model_world_height=**1.8**、viewer_root_world_y=**0.907031**（来自 GlbViewer 的 Box3 世界高度与根骨世界坐标）。
- 校正应用 UI 文案：data-retarget-correction-applied 元素显示“校正已实际应用到候选根节点 WAS_RetargetCorrection：scale=0.947368；Godot 实测骨架缩放 0.947368025779724、世界网格总高 1.79999935626984m、hips 世界 Y 0.907030522823334m”。
- **候选时间轴只读**：候选选中 was_retarget_walk 期间 data-timeline-readonly=true、data-timeline-version=""；保存按钮与新增按钮 disabled；显示“候选预览只读：当前查看的是未发布预览候选（v0002），事件与音效不可编辑，也不会写入原版本 v0001…”；API GET v0001 timeline?action=was_retarget_walk → source=manifest_default / events=[] / revision=0；直接 PUT 该候选片段 → **409 timeline_action_not_found**，之后仍 events=[] / revision=0。
- 退出候选：保留原动作后 data-timeline-readonly=false、data-timeline-version=v0001；原 Walking 真实播放（时间采样 0.0→0.25→0.5167→0.7666→1.0167→1.0333）；点击新增→保存 → 原 v0001 timeline?action=Walking 变为 source=stored、revision=1、events=[{event_type:event,…}]；was_retarget_walk 在原版本仍为 events=[] / revision=0。
- 缺前臂负例保持：blocked、标准动作全禁用、原 Walking 可播放（0→1.0332）、无 job/版本/pointer；480×849 与 light 主题截图；0 browser error。
- 截图：本目录 screenshots/was_round11_batch6_*.png（mapping_missing_1440x849、candidate_play_walk_1440x849、blocked_missing_forearm_1440x849、retarget_panel_480x849、retarget_panel_480x849_light）。

## 5. 自动回归

- backend/tests/test_round11_batch6.py 由 4 项增至 **6 项**（新增 retry 门禁回归、timeline API 候选片段拒绝回归；正例新增 applied correction / world bounds / wrapper / 通道断言）：
  - 定向运行：**Ran 6 tests in 21.189s — OK**（targeted_batch6_61.log）。
  - retry 回归覆盖：missing → retry_precondition ok=false/retarget_mapping_missing、POST retry 409、attempt/state 不变、无新 job；保存映射后不支持动作 → 409 retarget_action_unsupported / attempt 不变；有效映射 → retry_precondition ok、POST retry 200、真实执行 passed 且 attempt 增加、候选 v0002；内容变化 → stale → 409 retarget_mapping_stale / attempt 不变 → 刷新映射 revision 2 → retry_precondition ok；缺关键骨 blocked → 409 retarget_mapping_blocked / attempt 不变。
  - timeline 回归覆盖：对 v0001 PUT was_retarget_walk → 409 timeline_action_not_found、events=[]、revision=0、DB 无行；对版本真实拥有的 Walking PUT → 200 revision 1 且事件持久化。
  - test_round11_batch5.py 的 actions 缓存测试夹具改为直接写 DB 旧事件行（模拟历史遗留存储），其余断言不变；定向 test_round11_batch6 + test_round11_batch5 已跑通（6/6 与 4/4）。
- 既有 302 项全部保留未删除（现总 304 项）。

## 6. 完整回归与真实回归

- 完整 `run_tests.sh`（Mac 默认 TMPDIR，Blender 5.3.1 + Godot 4.8）→ **Ran 304 tests in 867.042s — OK（0 skipped）**，0 failure / 0 error / 0 skipped（既有 302 项全部保留 + 2 项 6.1 新回归：retry 门禁、timeline API 拒绝）；`vue-tsc --noEmit` 通过、Vite **108 modules / 1.48s**。日志：`full_tests.log`。
- 真实回归：真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`；真实 Chrome `UI_SMOKE_OK`（18 屏、cards=6、0 browser error）、`ROUND11_BATCH5_ANIMATION_UI_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`（日志 `regression_*.log`）。
- 原始只读 SHA：见 `original_sha256.txt`，52 骨 Meshy GLB 与用户两份 GLB/夹具/底账均未变化。
- 代码与文档卫生：`git diff --check` → DIFF_CHECK_EXIT=0；`python3 tools/check_docs_links.py` → `docs_links.log`。

## 7. 边界与未验证项

- 52 骨 Meshy 仍 diagnostic_only、来源/授权 missing、不计入验收覆盖、delivery_ready=false；真实独立剑/盾/剑鞘/独立体型/宽衣农民缺样阻塞保持。
- 12 动作仍 basic_placeholder；was_retarget_* 继承占位质量（walk 无脚 IK，校正后最低趾关节 −1.611mm；60Hz 握点漂移、脚滑无批准阈值保持）。
- 34 根非核心骨未驱动/透传（不声称手指/脚趾动画）；整体镜像/左右反向/异常比例/缺关键骨/重复骨名只阻断不自动修复；root_yaw 校正代码路径已实现但当前 52 骨样本 root_yaw=0°，未在非零 root_yaw 真实样本上实机验证（如实标注未验证）。
- 未实机 Blender 4.3.2/Linux/Godot 4.7.2；未调用收费 API、上传资产、安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；对外分发/公证暂缓。
- **声明**：R11-B6-01 / R11-B6-02 / R11-B6-03 仍为“整改中 / 待监督独立复验”，批次 6 不关闭、未进入批次 7；等待监督方基于新冻结快照重新运行原探针、真实 Mac/Chrome 与全量回归后再决定是否关闭。

