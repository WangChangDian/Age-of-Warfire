# 第十一轮收尾批次 5 证据：动作库多选闭环、握持/收剑切换、原地预览与双手边界

- 状态：**R11-B4-01 / R11-B4-02 / R11-B4-03 已由监督独立复验通过并关闭，批次 4 正式关闭；R11-B5-01、R11-B5-02、R11-B5-03 仍为“整改中 / 待监督独立复验”；批次 5 暂不关闭，暂不进入批次 6。**
- 基线：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`，保留批次 0～4.2 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、真实 headless Chrome。
- 保留边界：真实测试资产治理批次 3 已由监督关闭；真实底账仍为 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`。内置剑/盾为项目自有 procedural `development_fixture`；独立剑/盾/剑鞘/独立体型/宽衣农民等授权样本仍缺样阻塞。

## 1. 根因与修改

| 事项 | 原缺口/根因 | 本轮修改 |
|---|---|---|
| **R11-B5-01 动作库应用闭环与真实交付** | 12 个内置人形动作缺少机器可读的数据等级/质量局限；UI 未显式标注基础/占位；动作 manifest 只含基础创建信息，不含完整 fps/loop/track_bones/quality/events 校验；装备或动作派生版本不会把源版本的手写 time-line 事件带给保留片段；空选择仅禁用按钮但缺少直接原因。 | `resources/templates.json` 为 12 个标准人形动作补充 `data_grade=basic_placeholder` 与 `quality`（握点/脚滑或落地/循环/事件/所需装备/局限）及 `action_quality_policy`（脚滑硬阈值保持 null，不自造门禁）。`templates.py` 校验新字段。`pipeline.py` 将 action details 与模板质量元数据合并，保存 `action_validation`、`export_fps`、`timebase_rescale`、`action_event_validation`、`action_library_capabilities`、`action_quality_policy`；保留既有/手工动作的 source/details 与时长/轨道。新增 `_preserve_timeline_events()` 在 equip/actions 派生发布时把保留动作的手写时间轴事件复制到新版本并记录来源；equip manifest 携带源 `action_events`。`ACTION_ALGORITHM` 升级为 `apply-actions-v3`、`EQUIPMENT_ALGORITHM` 升级为 `apply-equipment-v3-preserve` 使旧缓存键失效。`AnimationView.vue` 增加基础/占位说明、逐动作质量卡、空选择直接原因与可见动作问题恢复按钮。 |
| **R11-B5-02 装备/握持/收剑切换联调** | 既有验证只有装备装配 follow-check（旋转骨骼后位移>5mm）与首/中/尾帧烘焙误差，缺少逐帧烘焙检查、Godot 侧真实握点漂移/脱手指标、导出/重导入动作轨迹/循环/事件一致性校验；Godot 默认 30fps 重采样使 12fps 烘焙的手骨局部漂移不可解释。 | `apply_actions.py: bake_socket_switches()` 逐帧（0..12，共 13 帧）比较实际与期望 helper 变形，记录 `max_matrix_error_all_frames`、`frames_checked`、`max_adjacent_deform_delta`、`step_into_switch`、`step_out_of_switch`、`max_step_after_switch`、`switch_continuity_ok`；`matrix_error_all_frames <= 1e-4` 硬门禁。`godot_verify.py` 增加 `expected_action_meta`、`expected_equipment`、`import_fps`：在 `.import` 中设置 `animation/fps`（按 actions 实际 `export_fps=12`）并保持 optimizer disabled；Godot 返回 `clip_metadata`（实际轨道骨名/关键帧数/时长/声明的 loop 在 Godot 中应用后的 loop_mode/事件时间是否在时长内）与 `equipment_grip_checks`（以装配记录的 socket bone 为基准，在声明 fps 帧点测量真实蒙皮后装备相对骨骼局部漂移；收剑动作额外测切换前手骨漂移、60Hz 切换连续性、结束后 hand.R 脱离与逐 60Hz 步长）。`pipeline._godot_step()` 对轨道/事件/循环/导入 fps/握点漂移/脱手/连续性 fail-closed 校验。`pipeline._expected_action_equipment()` 从 manifest assembly 与 socket_bake 生成期望装备节点。 |
| **R11-B5-03 原地预览与双手约束** | AnimationView 的“原地播放”只显示“按原动作播放”，“双手约束”只显示“暂不支持”，两者均无真实实现/显式拒绝链；不存在只影响预览的根位移处理。 | **原地预览（实现，预览专用）**：`GlbViewer.vue` 增加 `inPlace` prop；加载后从 Three.js skeleton 识别根骨（标准人形为 `hips`），分析各 clip 根 `.position` 轨道，内存中仅将根骨骼水平 X/Z 位移归零到起始值（保留竖向位移、根旋转与非根旋转/关节形变），不改源 GLB/已发布版本；关闭立即恢复原 clip。根轨道格式/非有限值等不可安全处理时 `supported=false`，UI 禁用并解释。`clip-motion` 事件把逐片段根位移信息送给 `AnimationView.vue`；无水平根位移片段禁用并显示“当前片段没有根骨骼水平位移，无需原地预览”；可用时 UI 明确“仅预览，不改文件”。DOM 诊断记录根水平位移、非根旋转角、有效/原始轨道最大位移。**双手约束（诚实禁用路径）**：`templates.json` 的 `action_capabilities.two_handed_constraint.supported=false` 带明确原因/恢复建议；AnimationView 显示禁用 ToggleSwitch 与直接原因；`batch.two_handed_constraint_requested()`、`_validate_action_params()`、`_resolve_actions()`、`normalize_options()`/`_effective_config()` 与 `pipeline._execute_action_pipeline()` 对 `two_handed_constraint=true` 显式拒绝为 409/`two_handed_constraint_unsupported`（恢复 `/model/equipment` + `open_equipment`），不静默忽略；批量预检同码 blocked。 |

### 修改文件清单（批次 5 新增/修改；此前批次未提交改动全部保留）

- 后端：`backend/warfire_asset_studio/{templates.py,batch.py,pipeline.py,godot_verify.py}`、`backend/warfire_asset_studio/blender_scripts/apply_actions.py`、`resources/templates.json`。
- 前端：`frontend/src/types.ts`、`frontend/src/components/GlbViewer.vue`、`frontend/src/views/AnimationView.vue`。
- 新增回归/探针：`backend/tests/test_round11_batch5.py`（2 项）、`tests/round11_batch5_animation_ui.py`、`tests/round11_batch5_real_probe.py`。
- 证据与文档：本目录、`apps/warfire_asset_studio/README.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`、`docs/{STATUS,PROJECT_LOG}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md`。
- 未修改 `.supervision/`、用户原始 GLB、历史 `final-review/*`；未 commit/push。

## 2. 行为与契约

### 动作库（R11-B5-01）

- 12 个标准人形动作全部标记 `data_grade=basic_placeholder`（基础/占位），不是正式战斗动作；逐动作握点/脚滑或落地/循环/事件/所需装备/局限见 `action_quality_table.{md,csv,json}`。`attack`/`draw_weapon` 需要 `hand.R`，`block` 需要 `hand.L`；其余保持既有无需装备分类。
- 动作名、实际时长、模板 fps/导出 fps、循环语义、模板轨道骨名、Godot 实际轨道骨名/关键帧、事件标记与 socket 切换帧均在 manifest 与 Godot 结果中交叉校验；`attack_peak @0.42s`、`socket_switch @0.5s(hand.R→sheath.R)` 与 `draw_weapon` 第 6 帧对齐。
- 保护：`only_missing` 追加不覆盖同名动作；手工/既有片段（示例手工片段 `manual_wave`）在 equip 与 actions 发布后仍保留原时长/轨道与手写事件；重复相同请求命中已发布缓存而不新增版本；损坏/不匹配保留片段由既有 R8 正式回归验证不发布/不改指针/不复用坏缓存。
- Godot 4.8 对 glTF 无原生 loop 标记；`manifest action_details.loop` 与模板一致，Godot 验证按 manifest/template 的 loop 策略设置 `Animation.loop_mode` 并确认应用结果（`applied_loop_mode` 1=循环、0=单次）；不把 glTF 导入默认 `LOOP_NONE` 冒充循环。

### 握持/收剑（R11-B5-02）

- 真实 Mac 探针用右手青铜短剑、左手太阳圆盾、sheath.R 罗马短剑，在 `mannequin_baseline` 与 `mannequin_scale072`（**仅尺度验证**：uniform scale 0.72，不冒充独立体型）上走 rig→equip→draw_weapon 候选预览→actions 正式发布→Godot 实播/重导入。
- Godot 设备握点指标（`mannequin_baseline`，声明 12fps 帧点）：`attack/block/idle/walk` 剑/盾/剑鞘最大握点漂移 **≤ 1.9e-6 m**（全 12 动作 baseline 最大 1.81e-6 m，均远低于 1mm 工程门禁）；`draw_weapon` 切换前手骨漂移 **4.93e-7 m**，13/13 帧 socket 烘焙最大矩阵误差 **1.79e-7**，`switch_continuity_ok=true`，结束后武器相对 hand.R 脱离 **1.7467 m**（已移至 sheath.R）。
- **真实质量局限（未冒充美术通过）**：12fps 烘焙在 60Hz 插值下，快速动作的手骨局部漂移会超过 1mm：`ranged_attack ≈ 0.308 m`、`build ≈ 0.169 m`、`attack ≈ 0.075 m`、`run ≈ 0.052 m`、`gather ≈ 0.048 m`、`death ≈ 0.032 m`、`elbow_test ≈ 0.013 m`、`walk ≈ 0.003 m`、`idle ≈ 3.3e-5 m`、`block ≈ 1e-6 m`、`draw_weapon ≈ 8.8e-4 m`（切换前）。这些值作为基础/占位动画的明确局限记录在 `action_quality_table.*` 与 Godot `equipment_grip_checks.interpolated_60hz_drift_m`；任务书未批准手柄插值硬阈值，不把该数值降级为“正式美术握持达标”。
- `draw_weapon` 候选预览不发布：候选版本 state=`candidate`，latest 保持 equip 版本，无 published pointer 变化；正式 action 发布版本 `v0005` 记录 `action_event_validation`、`socket_bake`、Godot switch/grip 指标，事件时间/socket 切换帧一致。
- 独立剑鞘网格/授权样本仍缺样未验证；仅验证 socket 烘焙下武器去向，不宣称独立剑鞘已验收。

### 原地预览与双手约束（R11-B5-03）

- 真实 Chrome 控制夹具 `root_motion_test`（复制 elbow_test 并给 hips 加真实 X 位移 0→1m→0）：
  - 关闭原地预览，第 7 帧（t≈0.5833s）：根骨水平位移数据最大 **1.0m**，真实评估水平位移 **1.000000m**，非根旋转角 **60.1852°**；
  - 开启原地预览：原 clip 最大水平 1.0m，**有效 clip 最大水平位移 0**，真实根骨水平位移 **0.000000m**，非根旋转角仍 **60.1852°**（完全保留）；根旋转轨道计数保持 1、根位移轨道计数 1（track 被仅内存归零 X/Z），关闭后根水平位移恢复 **1.000000m**；
  - 切换只改 Three.js 内存 clip，不创建 job、不创建版本、不改 latest、不改源 GLB SHA；UI 文本明示“仅预览，不改文件”；
  - 对无根水平位移片段（elbow_test）控件禁用并解释“当前片段没有根骨骼水平位移，无需原地预览；按原动作播放”；不可安全处理轨道会 `supported=false` 并禁用解释。
- 双手约束明确为**不支持路径**：`action_capabilities.two_handed_constraint.supported=false`，UI ToggleSwitch 始终禁用且显示直接原因；API `POST /api/jobs` 传 `two_handed_constraint=true` 返回 **409** `X-WAS-Precondition-Code: two_handed_constraint_unsupported`、恢复路由 `/model/equipment`/`open_equipment`，不新增 job/版本/指针；batch precheck 同码 blocked；管线适配器入口再次防御。未把“暂不支持”写成已通过。

## 3. 失败前→通过

- **冻结 4.2 基线快照** `/private/tmp/was_round11_batch4_2_audit_20270101_200822`（APFS 临时副本）运行新回归：`Ran 2 tests in 6.257s — FAILED (failures=2)`：
  - `action_library_quality_metadata...`：`elbow_test` 无 `data_grade`（`None != 'basic_placeholder'`）；
  - `action_multiselect_chain...`：equip 后手写时间轴事件变为 `manifest_default` 而非 `stored`（手写事件丢失）。日志：`red_4_2_new_tests.log`。
- **当前工作树定向**：`test_round11_batch5.py`（2/2）+ `test_p6_remediation.P6RemediationTests.test_draw_weapon_parent_switch_is_baked_and_reimported`（1/1）→ **Ran 3 tests in 36.115s — OK**。日志：`targeted_new_tests_and_p6.log`。
- **真实 Chrome 新 UI**：`tests/round11_batch5_animation_ui.py` → **`ROUND11_BATCH5_ANIMATION_UI_OK`**（动作库多选 5→单独试播 elbow_test 且选中保持 5→equip 后应用 actions→v0004 重新加载/重开页面 7 个片段齐全；`manual_wave` 与 `elbow_test` 手写事件保留；manifest/Godot 元数据、grip、draw_weapon 候选/发布/事件全部断言通过；原地预览开关真实差异与源只读；0 browser error）。日志：`chrome_animation_ui.log`；6 张截图：`screenshots/was_round11_batch5_*.png`。
- **真实 Mac 探针**：`tests/round11_batch5_real_probe.py --output .../real_probe.json` → **`ROUND11_BATCH5_REAL_PROBE_OK`**（baseline 12 动作全部实机 Blender 5.3.1 + Godot 4.8；scale0.72 副本仅尺度验证 6 动作；候选预览不发布；v0005 正式发布；13/13 帧 socket 切换误差与握点指标；手写时间轴事件保留；two_handed 409 边界）。日志/JSON：`real_probe.log`、`real_probe.json`。
- **真实 Mac 普通资产回归**：`round11_batch2_recovery_probe.py` → **`ROUND11_BATCH2_REAL_PROBE_OK`**（六行/换剑/补盾重试/取消/中断重启/损坏缓存/换版）。`real_recovery_probe.{log,json}`。
- **既有 Chrome 回归**：`ui_smoke.py` → **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；`round11_batch2_precondition_ui.py` → **`ROUND11_BATCH2_PRECONDITION_UI_OK`**；`round11_batch4_calibration_ui.py` → **`ROUND11_BATCH4_CALIBRATION_UI_OK`**（v2 pre-bind manifest，1440×849/480×849/浅色、0 error）。

## 4. 完整回归与只读核验

- `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR）：**Ran 295 tests in 751.118s — OK**，0 failure / 0 error / 0 skipped；既有 293 项全部保留 + 2 项新回归；`vue-tsc --noEmit` 通过；Vite **108 modules transformed，built in 1.19s**（仅既有 `GlbViewer` >500 kB chunk 提示）。日志：`full_tests.log`。
- `git diff --check` 与 `python3 tools/check_docs_links.py`：见本目录 `git_diff_check.log`、`docs_links.log`（最终结果：DIFF_CHECK_OK；DOC_LINKS_OK）。
- 原始只读 SHA（`original_sha256.txt`）：`textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，与 4.2 记录 diff 一致。

## 5. 未验证项与残余风险

- **缺样阻塞**：真实独立剑/盾/剑鞘/独立体型/宽衣农民等授权样本仍缺样；本轮 0.72 副本仅尺度验证，不冒充独立人体；独立剑鞘网格/正式美术握持未验收。
- **基础/占位质量**：12 个动作全部只标基础/占位；脚滑/落地无批准硬阈值、未做正式定量脚滑门禁；60Hz 插值握点漂移（最高 `ranged_attack ≈ 31cm`、`build ≈ 17cm`）明确保留为待美术/动画打磨风险，不宣称正式握持质量通过。
- **双手约束**：按明确不支持路径固定边界；未实现副手 IK/长武器约束；若未来开放，需重新设计元数据/约束并补真实长武器与转身挥击验收。
- 未实机 Blender 4.3.2（由显式版本矩阵阻断）；未调用收费 API、未上传资产、未安装 TRELLIS.2；未做长时大批量压测、正式复杂美术人工验收、Tauri 原生窗口逐按钮人工体验；ad-hoc 对外分发/公证暂缓。
- 既有旧 P6 UI 脚本 `p6_remediation_ui.py` 在导入的 `mannequin_rig` v0001（缺 `was_bone_rest`）上先操作权重笔刷时被当前 `weight_edit` 前置以缺权威 rest record 阻断（脚本未按 R10 后政策先复用/确认骨架；本轮未修改该脚本，未计入批次 5 通过项）；本批 backend P6 `draw_weapon_parent_switch_is_baked_and_reimported` 通过，且 `round11_batch4_calibration_ui` / `round11_batch2_precondition_ui` / `ui_smoke` 均通过。
- **提交状态**：未 commit/push；`.supervision/` 未修改；用户原始 GLB 只读。

## 6. 证据文件索引

- `action_quality_table.md` / `.csv` / `.json`：12 动作质量/局限/测量表。
- `real_probe.json` / `.log`：baseline 12 动作 + 0.72 尺度副本真实 Mac Blender/Godot 指标与边界。
- `chrome_animation_ui.log`、`screenshots/was_round11_batch5_*.png`：真实 Chrome 全流程、原地预览开关与 480/浅色截图。
- `full_tests.log`、`targeted_new_tests_and_p6.log`、`red_4_2_new_tests.log`：完整/定向/失败前日志。
- `real_recovery_probe.{json,log}`、`existing_chrome_ui_smoke.log`、`existing_chrome_precondition.log`、`existing_chrome_calibration.log`：回退回归。
- `original_sha256.txt`、`git_diff_check.log`、`docs_links.log`：只读原件与文档卫生证据。
