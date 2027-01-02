# 第十一轮收尾批次 6 证据：异构骨架静态语义映射与标准动作重定向预览

> **批次 6.1 修正说明（最新）**：监督复验发现三项阻断后，已在批次 6.1 修复：校正已实际应用到候选（WAS_RetargetCorrection 根节点 + was_retarget_* translation/scale 通道；preview_height 1.799999m、hips 0.907030m；Godot 实测 0.947368/0.907031/1.799999；Three.js modelWorldHeight 1.8/rootWorldY 0.907031）；retry_precondition 不再绕过 retarget 门禁；候选预览期间时间轴只读且 PUT 候选片段到原版本返回 409。**本文件是批次 6.0 的历史自测记录**（其中“校正仅写入报告”“候选 SHA 79dd392c…”等为 6.0 当时状态），最新证据见 `docs/warfire_asset_studio/evidence/round11_batch6_1/README.md`；R11-B6-01/02/03 仍为整改中 / 待监督独立复验。

- 状态：**R11-B6-01 / R11-B6-02 / R11-B6-03 均为“整改中 / 待监督独立复验”；批次 6 等待监督方独立复验后再决定是否关闭。** 本目录只记录开发侧自测，不自行关闭监督问题。
- 基线：worktree /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0、分支 was-final-audit-batch0、HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976；保留批次 0～5.1 全部未提交改动；未 commit/push、未改 .supervision/、未改用户原始 GLB、未改历史 final-review/*。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、Python 3.13、真实 headless Chrome。
- 已关闭前置：批次 3/4/5（含 5.1）已由监督独立复验关闭；真实底账仍为 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / delivery_ready=false。52 骨 Meshy 诊断模型仍是 diagnostic_only、来源/授权 missing，不计入验收覆盖。

## 1. 根因与修改

| 事项 | 原缺口 | 本轮修改 |
|---|---|---|
| **R11-B6-01 静态姿态语义映射、轴向/比例/接地校正** | 52 骨 mixamorig:* 骨架与标准 18 骨模板命名/静姿轴向/比例不同；既有实现只做名称判断（action_precondition → missing_joint），只能提示“当前还不能自动转换骨架”，没有静姿分析、语义角色映射、校正与接地依据。 | 新增纯 Python 模块 backend/warfire_asset_studio/skeleton_retarget.py：读取 GLB 节点层级/世界矩阵/skin 关节，计算每根骨静姿世界位置、正交化世界基、父子关节、骨段长度；把“名称匹配线索”与“经静姿核验的语义映射”分开——18 个核心角色（hips/spine/neck/head、左右 clavicle/upper_arm/forearm/hand、左右 thigh/shin/foot）逐角色解析；重复候选 → ambiguous，无候选 → missing，父角色未映射/祖先链不一致 → parent_unmapped/hierarchy_mismatch，根骨仍有父关节 → merged_root，左右骨未按“角色左侧=世界 +X”分布 → side_mismatch，零长骨/左右不对称/腿长身高比/臂长身高比/头高/脚底高度/肩宽/髋宽越界 → proportion_anomaly。非核心骨（手指 30、脚趾 2、Spine1/Spine2 辅助 2）明确 policy=passthrough_undriven、不写轨道、不声称已驱动。校正记录含：模板规范静姿帧（由 resources/templates.json head/tail + Blender roll=0 → glTF Y-up 计算）、逐角色 axis_correction_matrix（A=R_source^T·R_target）、height_scale、髋高/目标髋高与残差、ground_offset/grounding_residual、root_yaw_deg、旋转迁移规则 world_delta_conjugation。 |
| **R11-B6-02 真实重定向预览与回退** | 没有可播放的异构骨架标准动作预览；无法在不改原始 GLB 的前提下生成可复核产物；无接地/形变数值门禁；无“保留原动作”的明确路径。 | skeleton_retarget.bake_retarget_preview() 以**追加式 GLB 写入**把标准动作烘焙为新片段 was_retarget_<action>：对每个轨道按 q_source_local = A·q_target_local·A⁻¹ 做静姿轴共轭旋转迁移（非复制四元数），A = R_source_rest^T·R_target_rest；q_local_new = q_rest_local · q_delta_source 写回 node rotation 轨道。原始 JSON 子树（nodes/meshes/skins/materials/textures/images/原 animations/原 bufferViews/accessors）与原始 BIN 前缀**保持不变**，只在尾部追加 bufferView/accessor/animation。verify_original_preserved() 重新读取源与预览 GLB，逐项核对原片段 JSON 哈希、图像/材质/网格/节点/skin、bufferView/accessor 前缀与原始二进制字节全部一致，且无多余片段。_motion_metrics() 做纯 FK 数值证据（各核心关节位移、最大非根旋转、左右脚前后摆反向相位、最低关节 Y/离地）；validate_preview_metrics() 门禁（接地残差 ≤0.02m、根朝向 ≤30°、片段不得塌缩 <5mm 或爆走 >1.5×身高、walk/run 必须左右反相）。pipeline._execute_retarget_preview_pipeline() 生成**候选预览版本**（operation=retarget_preview、state=candidate、retarget.state=preview_candidate_not_published），真实 Godot 4.8 verify_glb 对全部片段（原 Running/Walking + 新片段）逐段形变与时长验证（godot.rule_version=v3），并断言新片段 max_deformation_m ≥ 0.001；**从不写 latest / published pointer**；相同请求命中候选缓存（不重复版本）。api.py 新增 GET /api/assets/{id}/retarget、PUT /api/assets/{id}/retarget/mapping、POST /api/jobs type=retarget_preview（前置 409：retarget_mapping_missing/stale/blocked/action_unsupported/source_not_skinned，不创建 job）。batch.retarget_preview_precondition() 为 API/执行层共用权威门禁；pipeline._manifest_matches_version() 对 retarget_preview 复用同样做 Godot v3 全片段证据 + 保留证据校验。 |
| **R11-B6-03 映射审阅、持久化与回归** | 无映射记录、无版本/内容绑定、无 CAS；UI 只显示“当前还不能自动转换骨架”。 | db.py SCHEMA_VERSION 14→15，新增 retarget_mappings（asset_id 主键 + asset_version、content_sha256、content_bytes、template_id、rule_version、correction_version、source_joint_count、source_joint_names_sha256、mapped_count、total_roles、status、report_sha256、report_json、revision）；upsert_retarget_mapping 在 BEGIN IMMEDIATE 事务内做 revision CAS（陈旧 revision 抛 StaleRevisionError → API 409 retarget_mapping_revision_conflict；已有记录时省略 revision → 409 retarget_mapping_revision_required）。mapping_record_state() 校验 asset_version / GLB SHA / bytes / 源骨集合哈希 / 模板 / 规则版本 / 校正版本 / status，任一不符 → stale 并列出 stale_fields。AnimationView.vue 左侧动作库新增“异构骨架适配”面板：核心角色 mapped/total、映射记录状态、未驱动/透传统计与分类、校正/接地摘要、逐角色阻断原因（中文）、保存/重新分析映射按钮、idle/walk 重定向预览按钮、候选版本信息（“预览候选（未发布）”、保留的原片段/新片段/Godot 形变段数）、在 Three.js 预览候选 / 保留原动作（退出候选预览）；候选 GLB 通过 /api/assets/{id}/versions/{v}/file 载入真实 Three.js GlbViewer 播放（effectiveVersion 仅用于预览，不改 version/latest）；无法适配时禁用标准动作复选框并保留原片段播放。 |

### 修改文件清单（批次 6 新增/修改；此前批次未提交改动全部保留）

- 后端新增：backend/warfire_asset_studio/skeleton_retarget.py（静姿语义映射、校正、追加式 GLB 重定向烘焙、保留校验、运动/接地指标）。
- 后端修改：backend/warfire_asset_studio/db.py（schema 15、retarget_mappings 与 CAS upsert/查询）、backend/warfire_asset_studio/pipeline.py（RETARGET_PREVIEW_OPERATION/RETARGET_ALGORITHM、make_cache_key 分支、_manifest_matches_version 证据校验、_execute_retarget_preview_pipeline、execute_job 分发与纵深门禁）、backend/warfire_asset_studio/batch.py（retarget_preview_precondition、recovery 目标/码）、backend/warfire_asset_studio/api.py（GET /assets/{id}/retarget、PUT /assets/{id}/retarget/mapping、retarget_preview job 类型与创建前门禁）。
- 前端修改：frontend/src/views/AnimationView.vue（异构骨架适配面板、映射保存、重定向预览 job、候选 Three.js 预览/退出候选、effectiveVersion 仅预览、诊断 data 属性）、frontend/src/store.ts（job 标签）。
- 新增测试/探针：backend/tests/test_round11_batch6.py（4 项）、tests/round11_batch6_retarget_ui.py（真实 Chrome）、tests/round11_batch6_retarget_probe.py（真实 Mac 探针）。
- 证据与文档：本目录（mapping_report.json、retarget_probe.json、artifacts/、screenshots/、chrome_retarget_ui.log、full_tests.log）、apps/warfire_asset_studio/README.md、.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md、docs/{STATUS,PROJECT_LOG}.md、docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md。
- 未修改 .supervision/、用户原始 GLB、历史 final-review/*；未 commit/push。

## 2. 52 骨 Meshy 诊断模型真实映射结果（mapping_report.json）

- 源：WarfireAssetStudio/测试GLB模型/古埃及/士兵/Meshy_AI_textured_mesh_20261228_animate.glb（只读，SHA-256 df7ccca1…b5655；**52 关节 / 2 原片段 Running 0.633s、Walking 1.033s / 1 张 2048×2048 PNG 贴图**）。
- 结果：**status=mapped，18/18 核心角色全部通过静姿校验**；mapping_sha256=e6c200f78ac9fb97c62341e29ddb5720c240d5c446513929d2e370cfd612e814。
- 映射：hips→mixamorig:Hips、spine→mixamorig:Spine（Spine1/Spine2 为未驱动透传的中间骨）、neck→mixamorig:Neck、head→mixamorig:Head、clavicle.L/R→mixamorig:Left/RightShoulder、upper_arm.L/R→Left/RightArm、forearm.L/R→Left/RightForeArm、hand.L/R→Left/RightHand、thigh.L/R→Left/RightUpLeg、shin.L/R→Left/RightLeg、foot.L/R→Left/RightFoot。
- 逐角色记录：rest_world_position、rest_world_basis（3×3 正交化世界基）、parent_joint、intermediate_bones、bone_length_m、name_clues、target_rest_frame、axis_correction_matrix、reasons=[]。
- 未驱动/透传 34 骨：finger 30、toe 2、spine_or_twist_auxiliary 2（Spine1/Spine2），全部 policy=passthrough_undriven，不写轨道、不声称已驱动。
- 校正/接地：height_scale=0.947368（1.900m→1.800m），source_hip_height_m=0.957421→scaled_hip_height_m=0.907031（模板目标 0.8874，残差 0.019631m），ground_offset_m=0.0、grounding_residual_m=0.0（网格最低 Y≈0），root_yaw_deg=0.0（spread 9.866°），rotation_transfer_rule=world_delta_conjugation。
- 比例：身高 1.632812m（关节）、腿长/身高 0.522426、臂长/身高 0.335982、肩宽/身高 0.236、髋宽/身高 0.136、头在髋上 0.682813m、脚在髋下 0.83125m —— 全部在允许区间内。

## 3. 真实重定向预览产物（retarget_probe.json、artifacts/）

- 真实 Mac 探针 apps/warfire_asset_studio/tests/round11_batch6_retarget_probe.py --output .../retarget_probe.json → **ROUND11_BATCH6_REAL_PROBE_OK**（真实 FastAPI + Godot 4.8 导入验证；导入/保存映射/创建 job 走公开 API）。
- 保存映射 PUT /api/assets/{id}/retarget/mapping {version:v0001, revision:0} → 200 ok=true / mapping_state=current / revision=1；随后相同 body 缺 revision → 409 retarget_mapping_revision_required，陈旧 revision → 409 retarget_mapping_revision_conflict。
- POST /api/jobs {type:retarget_preview, actions:[idle, walk]} → passed：
  - **候选版本 v0002，state=candidate，operation=retarget_preview，parent_version=v0001；latest 仍为 v0001，无 published/<asset>/current.json**。
  - manifest actions = [Running, Walking, was_retarget_idle, was_retarget_walk]；retarget.state=preview_candidate_not_published、candidate_published=false、mapping_sha256=e6c200f7…、mapping_revision=1。
  - 产物 artifacts/retarget_preview_v0002.glb：4,769,488 bytes，SHA-256 79dd392c5b547d47997ebe046764e725e38096aefb06dfa4d19044c3ed2e8902（源 4,766,444 bytes；追加 3,044 bytes，原二进制前缀 SHA-256 前后同为 ef22a5ca43e556595dd197d31206a270713363d9a01b2262b227a95e781f61a5）。
  - **保留证据全部为真**：original_clips_preserved（Running/Walking 的 JSON 哈希不变）、new_clips_present、images_textures_materials_preserved、meshes_nodes_skins_preserved、buffer_views_prefix_preserved、accessors_prefix_preserved、original_buffer_bytes_preserved；unexpected_clips=[]；inspect_glb(candidate).ok=true。
  - **真实 Godot 4.8 形变证据（rule v3，全片段）**：Running passed 0.6333s / max 1.4152m / 1920 顶点；Walking passed 1.0333s / 0.7753m / 1920；was_retarget_idle passed 1.0s / 0.0373m / 974；was_retarget_walk passed 1.0s / **0.6460m** / 1753。
  - FK 数值证据：idle 最大关节位移 0.0191m（hand.L）、最大非根旋转 2.5°、脚最低关节 Y 始终 = rest 0.0074m（max_foot_lift_m=0）；walk 最大关节位移 **0.3691m**（foot.L）、最大非根旋转 **25.0°**、左右脚前后位移反相（gait_counter_phase_z=true；foot.L z≈−0.356、foot.R z≈+0.361）、最低趾关节 Y 相对静止 −0.0017m（无脚 IK 的占位走步，穿地 <2mm）、displacement_within_height_limit=true；validate_preview_metrics.ok=true（接地残差 0.0m ≤0.02m、根朝向 0°≤30°、无塌缩/爆走、步态反相）。
  - 相同请求重跑：cache_hit=true 复用候选 v0002，不产生重复版本、不发布。
- 负例（缺关键骨）：复制后把 mixamorig:LeftForeArm 改名 → 分析 status=blocked、mapped 16/18，blockers：forearm.L missing_role（缺核心角色）+ hand.L parent_role_unmapped；API GET /retarget → status=blocked / mapping_state=blocked / preview_precondition.code=retarget_mapping_blocked；PUT mapping → 200 ok=false/status=blocked 不保存可用记录；POST job → **409 retarget_mapping_blocked，jobs_delta=0，versions 仅 v0001，latest v0001，无 pointer，原片段 Running/Walking 保留**。负例副本 artifacts/negative_missing_forearm.glb。
- 原始 52 骨 GLB SHA-256 探针前后一致（df7ccca1…b5655）。

## 4. 真实 Chrome UI（chrome_retarget_ui.log、screenshots/）

tests/round11_batch6_retarget_ui.py → **ROUND11_BATCH6_RETARGET_UI_OK**（0 browser error）：
- 52 骨正例：动作页左侧出现“异构骨架适配”面板，**核心角色映射 18/18、映射记录 missing→（点击保存）→current、未驱动/透传 34 骨（finger 30 / spine_or_twist_auxiliary 2 / toe 2）**，校正摘要显示 1.9m×0.947368→1.8m、髋高残差 0.019631m、接地残差 0m、根朝向 0°、world_delta_conjugation；未保存映射前只有“分析并保存映射”，无重定向按钮；保存后出现“重定向预览：idle（待机）”/“重定向预览：walk（行走）”。
- 点击 walk 预览 → 任务 passed → 面板出现 **预览候选 v0002 · 预览候选（未发布）**，保留原片段 Running/Walking + 新片段 was_retarget_walk；UI 自动把候选 GLB 载入真实 Three.js GlbViewer：data-lifecycle=running、animationClip=was_retarget_walk、连续 8 次采样 animationTime=[0.0, 0.2666, 0.5166, 0.7665, 0.0332, 0.2832, 0.5333, 0.7832]（循环推进）、animationNonRootRotationDeg=3.3201；API 核对 latest 仍 v0001、候选 state=candidate、retarget.validation.ok=true、preservation.ok=true、Godot 形变 3 段全 passed。
- 点击“保留原动作（退出候选预览）”→ 片段列表回到 Running/Walking；点击原 Walking 的播放 → 时间采样 [0.0167, 0.2667, 0.5166, 0.7666, 1.0333…] 真实推进到片段结束。
- 负例（缺前臂）：面板 status=blocked，阻断项 forearm.L missing、hand.L parent_unmapped（含中文原因），摘要“无法自动适配…已保留原动作播放（Running / Walking），标准动作已禁用，不会创建预览版本”；标准动作复选框全部禁用、无重定向按钮/候选；原 Walking 片段仍可播放（时间采样 [0.0, 0.25, 0.5, 0.7666, 1.0166, 1.0333]）；API versions 仅 v0001、无 retarget_preview job、无 pointer。
- 截图：screenshots/was_round11_batch6_mapping_missing_1440x849.png、was_round11_batch6_candidate_play_walk_1440x849.png、was_round11_batch6_blocked_missing_forearm_1440x849.png、was_round11_batch6_retarget_panel_480x849.png、was_round11_batch6_retarget_panel_480x849_light.png（480 宽无横向溢出；light 主题）。

## 5. 自动回归

- 新增 backend/tests/test_round11_batch6.py（4 项，真实 Godot）：定向 Ran 4 tests in 13.086s — OK（round11_batch6_targeted.log）。覆盖：52 骨映射正例（18/18、34 透传、校正/接地/比例、轴校正矩阵）+ 保存映射 CAS + 缺 revision/陈旧 revision 409 + 不支持动作 409 无 job + retarget_preview 候选（不发布/不写 pointer/latest 不变、原片段与贴图保留、Godot 全片段形变、FK 位移/接地/反相、缓存命中、候选文件 SHA）；负例（缺关键骨 / 重复骨名 / 左右名称互换 / 异常比例，各自带 role+code+中文原因，保存不落可用记录、job 409 无 job/版本/pointer，原片段保留）；映射失效（内容 SHA/bytes 变化 → stale → job 409 → 用当前 revision 重新保存 revision 2 → 旧 revision 409；版本变化 / 源骨集合变化 / 规则版本变化字段级 stale）；标准 18 骨 mannequin_rig.glb 映射 18/18、0 透传、轴校正矩阵与标准静姿帧一致、既有 actions 前置条件仍 ready。
- 既有 298 项全部保留未删除。
- 真实回归（另跑）：UI_SMOKE_OK、round11_batch5_animation_ui.py → ROUND11_BATCH5_ANIMATION_UI_OK、round11_batch5_real_probe.py → ROUND11_BATCH5_REAL_PROBE_OK、round11_batch2_recovery_probe.py → ROUND11_BATCH2_REAL_PROBE_OK、round11_batch4_calibration_ui.py → ROUND11_BATCH4_CALIBRATION_UI_OK（日志见本目录 regression_*.log）。

## 6. 完整回归

- `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR）：**Ran 302 tests in 855.316s — OK（0 skipped）**，0 failure / 0 error / 0 skipped（既有 298 项全部保留 + 4 项 R11-B6 新回归：`test_round11_batch6.py`）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed，built in 1.62s**（仅既有 GlbViewer >500 kB chunk 提示）。日志：`full_tests.log`。

- 代码与文档卫生：git diff --check → DIFF_CHECK_EXIT=0；python3 tools/check_docs_links.py → DOC_LINKS_OK files=141 links=825 images=1；原始只读 SHA 复核见 original_sha256.txt（52 骨 Meshy GLB 与用户两份 GLB/夹具/底账均未变化）。

## 7. 边界与未验证项

- **缺样阻塞**：真实独立剑/盾/剑鞘/独立体型/宽衣农民等授权样本仍缺样；52 骨 Meshy 诊断模型仍 diagnostic_only、来源/授权 missing，不计入验收覆盖；delivery_ready=false 保持。
- **基础/占位质量**：12 个标准动作仍 basic_placeholder；重定向后的 was_retarget_* 片段继承该占位动作语义（walk 为无脚 IK 的占位走步，最低趾关节相对静止 −1.7mm），不宣称正式美术/动作质量通过；60Hz 插值握点漂移与脚滑无批准阈值等既有边界保持。
- **非核心骨**：52 骨中 34 根非核心骨（手指、脚趾、Spine1/Spine2）为 passthrough_undriven，只随父骨刚性运动，未驱动；不声称手指/脚趾动画。
- **轴向/比例边界**：仅对“按 glTF Y-up、角色面向 +Z、角色左=+X”且比例在允许区间内的骨架自动映射；整体镜像/左右反向、异常比例、缺关键骨、重复骨名按阻断处理（中文原因 + 恢复入口），未实现自动轴向翻转或镜像修复。
- **未实机**：Blender 4.3.2/Linux/Godot 4.7.2；未调用收费 API、未上传资产、未安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；对外分发/公证暂缓。
- **声明**：R11-B6-01/R11-B6-02/R11-B6-03 均为“整改中 / 待监督独立复验”；等待监督方基于新冻结快照独立复验后再决定是否关闭批次 6 并进入批次 7（骑乘/战车合成）。

