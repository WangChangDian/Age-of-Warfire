# Warfire Asset Studio V1.0（轻量版）

开发期本地资产生产工作台，技术栈为 **Tauri 2 + Vue 3/TypeScript + Three.js + 本地 FastAPI/WebSocket + SQLite**。生产处理使用本机 Blender CLI、模板/动作库与 Godot 4.8 验证，不依赖云端服务或 Codex 运行时。

## 当前状态（第十一轮收尾批次 11：**R11-B11-01、R11-B11-02、R11-B11-03 整改中 / 待监督独立复验**；批次 11 暂不关闭；批次 10（R11-B10-01/B10-02/B10-03）、批次 9（R11-B9-01/B9-02/B9-03）、批次 8（R11-B8-01/B8-02/B8-03）、批次 7（含 7.1）已由监督独立复验通过并全部关闭；批次 6（含 6.2）、批次 5（含 5.1）、批次 4、真实测试资产治理批次 3 已关闭；缺样类别缺样阻塞，delivery_ready=false）

- **第十一轮收尾批次 11（2027-01-02，R11-B11-01、R11-B11-02、R11-B11-03 整改中 / 待监督独立复验）**：只读重算 `WarfireAssetStudio/` 主清单 91 项（4 处差异）、UI 清单 27 项（3 处差异）、baseline 清单 45 项（0 差异）及 101 个交接文件；4+3 差异明确裁决为**保留旧包**（不改旧文件/SHA256SUMS/审计历史），另建新版本快照 `docs/warfire_asset_studio/evidence/round11_batch11/delivery/round11-batch11-2027-01-02/`（2655 条 SHA-256、源码快照、独立 manifest）；旧 `/Users/wangchangdian/Downloads/WAS-final-audit` 12 文件保持只读。最终 Release `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`：`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK`、strict codesign valid；R10-19 实跑 Blender 绑定后 bundle files/digest 不变、`pycache=0`、strict codesign 与 `package_verify --smoke` 保持通过；源码→Release→临时安装副本后端 **41/41**，三份 App 全量快照 digest `88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5`（2414 files/0 symlinks）一致；完整 `run_tests.sh` → **Ran 321 tests in 889.876s — OK（0 skipped）**，vue-tsc 通过、Vite **110 modules / built in 1.11s**；`ui54_results.csv` 继续如实记录通过 15/部分 9/未执行 30（未执行不计通过）；原始 GLB/夹具/底账 SHA 未变；未 commit/push、未改 `.supervision/`；证据见 [批次 11 证据](../../docs/warfire_asset_studio/evidence/round11_batch11/README.md)。
- **历史第十一轮收尾批次 10 自测（监督后续已复验通过并关闭 R11-B10-01/B10-02/B10-03，批次 10 正式关闭）**：预处理页逐项对齐真实边界——统一尺寸/自动贴地只作后续绑前校准/绑定默认值且静态/非人形禁用，校正朝向与 3D 定位保持禁用并显示中文原因/恢复入口，居中复位、当前版本重检、零边界禁用填孔、候选保留/确认应用/已发布缓存去误标、纹理人工复核提示、资产类别下一步路由与治理加载门禁均落到真实行为；通知支持堆叠/逐条关闭/悬停与键盘聚焦暂停恢复/错误与成功语义/可操作恢复入口/模态上方关闭且还焦；54 条术语全部可逐项触发并支持外部点击、Esc 只关 tooltip 与还焦；帮助双栏/快捷键/滚动索引、长名称 elision（状态栏/标签/Equipment/Batch/Library/未保存模态）、模型对比入口与 WKWebView 480px 原生交通灯安全区完成；重建 Release `.app` 通过 `WAS_BUNDLE_VERIFY_OK files=2414 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK` 与 strict codesign；真实 Tauri/WKWebView **ROUND11_BATCH10_WKWEBVIEW_OK**（13 页×4 布局=52 场景、60 张截图、54 术语集合、通知/键盘/长名称/错误态/480 抽屉真实鼠标）；真实 Chrome **ROUND11_BATCH10_UI_OK**（63 张截图、52 布局、0 browser error）；`UI_SMOKE_OK`（18 屏/0 error）、`A11Y_UI_OK`、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`ROUND11_BATCH3_GOVERNANCE_UI_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；完整 `run_tests.sh` → **Ran 318 tests in 934.261s — OK（0 skipped）**，vue-tsc 通过、Vite **110 modules / built in 1.58s**；`ui54_results.csv` 54 行记录为通过 15 / 部分 9 / 未执行 30（未执行不计通过）；原始 GLB/夹具/底账 SHA 未变；未 commit/push、未改 `.supervision/`；证据见 [批次 10 证据](../../docs/warfire_asset_studio/evidence/round11_batch10/README.md)。
- **历史第十一轮收尾批次 9 自测（监督后续已独立复验通过并关闭 R11-B9-01/B9-02/B9-03，批次 9 正式关闭）**：真实 56MB 建筑（58,814,128B / 2,450,558 面 / 1,225,268 顶点）与 40,000 面贴图角色只读基准；`glb_inspect` 改紧凑 memoryview/流式检查与 SHA 校验缓存，峰值 RSS 约 1.67GB→596MB、重复大文件导入 0.05s、重复详情 0.074s；上传改流式写盘 + 线程检查；`GlbViewer` 按需绘制、失活/隐藏停 RAF、相机恢复、缓存 6 视图/384MiB LRU 并保留草稿/Blob 租约；库内大模型跳过缩略 3D、真实预览仍用完整原文件；动画音频失活停止、片段/草稿/播放时间恢复；错误/取消清理、刷新恢复单一 WebSocket。真实 Mac `ROUND11_BATCH9_REAL_PROBE_OK`（21/21 检查；5 标签 20 次切换 avg 23.79ms/max 102.50ms，Chrome group RSS 峰值 1858.27MB 含约 816MB headless 空载基线，DOM nodes/JS heap 无单调增长）；真实 Chrome 1440×849/480px/浅色/加载/错误截图、`UI_SMOKE_OK`（18 屏/0 error）；完整 run_tests.sh → **Ran 315 tests in 884.746s — OK（0 skipped）**，vue-tsc 通过，Vite **109 modules / built in 1.10s**；原始夹具/用户 GLB/底账 SHA 未变；未 commit/push、未改 .supervision/；证据见 [批次 9 证据](../../docs/warfire_asset_studio/evidence/round11_batch9/README.md)。
- **第十一轮收尾批次 8（2027-01-02，监督独立复验通过并关闭 R11-B8-01/B8-02/B8-03，批次 8 正式关闭）**：同版本绑定输出可导入 Godot 的动态/静态 `model.glb` + 基础精灵图集 + Team Color 遮罩图集 + manifest/events/音效；动态 8 方向×12fps×1s=96 帧、静态单帧单方向，基础/遮罩共享行列/pivot/frame_coords；新增 `was-dual-artifact-export-v1`、`godot-sprite-atlas-v2`、`godot-animation-coverage-v3` 双 Godot 实测，逐帧禁染/可染统计与 8 色共用图集逐像素校验；事件/音效修改只同步事件与声音并重验 Godot，不重绘 96 帧；单环节失败可重试且原版本/latest/pointer 不变；服务端 manifest SHA-256 摘要锚点使资产/图集/遮罩/报告/清单/缓存篡改 fail-closed。真实 Mac `ROUND11_BATCH8_REAL_PROBE_OK`（静态 1 帧、动态 96 帧、768×512 双图集）；真实 Chrome `ROUND11_BATCH8_EXPORT_UI_OK`（1440×849/480px/浅色、0 browser error）与 `UI_SMOKE_OK`（18 屏/0 error）；完整 run_tests.sh → **Ran 310 tests in 936.454s — OK（0 skipped）**，vue-tsc 通过，Vite **108 modules / built in 1.13s**；原始夹具/用户 GLB/底账 SHA 未变；未 commit/push、未改 .supervision/；证据见 [批次 8 证据](../../docs/warfire_asset_studio/evidence/round11_batch8/README.md)。
- **第十一轮收尾批次 7.1（2027-01-02，监督后续已复验通过并关闭 R11-B7-01/B7-02/B7-03，批次 7 正式关闭）**：监督独立复验确认 R11-B7-01 Mac 复现归因与 R11-B7-02 终态边界/容量/换人/真实转向同步/轮轴门禁通过并关闭。R11-B7-03-R1 修复旧报告证据失真：MountsView 对 seat 旋转跟随/旋转行程/位置跟随/位移行程要求全部 seat 有限非负数才按实测显示，任一缺失/非法显示“未测量”；根运动通道/移除数/重复根位移及轮轴字段同样严格校验，缺失不按 0/否兜底；新增 data-evidence-state、data-evidence-unmeasured-warning 与“旧报告未测量/重新合成”提示，保留“合成并验证”恢复入口，不写回历史报告。真实 Chrome 旧+新报告回归 ROUND11_BATCH7_1_LEGACY_UI_OK：修复前旧报告显示 0.000°/0.00°，修复后显示未测量/需重新合成，已测位置/根运动/轮轴字段保留；再次移除位置/根运动字段也全部显示未测量；点击真实重新合成后新报告恢复 1.73e-5°/45.00° 等数值。ROUND11_BATCH7_MOUNTS_UI_OK、UI_SMOKE_OK（18 屏/0 error）、ROUND11_BATCH7_REAL_PROBE_OK 保持；完整 run_tests.sh → Ran 308 tests in 965.357s — OK（0 skipped），vue-tsc 通过，Vite 108 modules / built in 1.60s；原始夹具/用户 GLB/底账 SHA 未变；未 commit/push、未改 .supervision/；证据见 [批次 7.1 证据](../../docs/warfire_asset_studio/evidence/round11_batch7_1/README.md)。
- **历史批次 6/6.1/6.2 条目说明**：下列批次 6 相关条目保留当轮自测快照；监督后续已确认批次 6（含 6.2）通过并正式关闭 R11-B6-01/R11-B6-02/R11-B6-03，当前状态以本页顶部批次 11 记录为准。

- 监督方第十轮最终复验确认 **R9-03/R9-04/R9-05 继续关闭**；R10-01/04/05/06/07/08/09/10/12/14/15/16 通过并保持关闭；R8-01/R8-02/R8-05/R8-06 已关闭，R8-03/R8-04 维持只保留第三方 Linux 4.3.2 审计记录、由显式验证矩阵阻断，不开发 4.3.2 兼容。
- 历史第十一轮收尾批次 5.1 自测（后续监督复验通过并关闭：R11-B5-01/R11-B5-02/R11-B5-03 全部关闭，批次 5 正式关闭；2027-01-01，当时 R11-B5-03 已关闭、R11-B5-01/02 待复验）：修复 R11-B5-01-R1 派生时间轴事件缓存不一致——`pipeline.make_cache_key` 的 `equip`/`actions` 分支纳入 `timeline_events`；新增 `_timeline_event_snapshot()`（逐动作 time_seconds/event_type/label/sound_id/target/metadata 规范排序 + 该动作 timeline revision）、`_source_action_names()`、`_predicted_preserved_action_ids()`；equip 快照覆盖源版本全部已存事件，actions 只覆盖最终 preserved_ids（生成/替换片段不参与、不复用旧事件）；`_preserve_timeline_events()` 改为幂等（仅目标 revision==0 且无存储行才复制，冲突保留目标状态），非 preview 的 cache-hit 重试补拷中断事件，actions cache-hit 同时补写 `asset_actions`。E1→E2 修改后相同 equip/actions 请求不再命中旧缓存，而是发布携带 E2 的新版本（equip v0002→v0003、actions v0003→v0004）；源事件未变仍 `cache_hit=true`；删除/重建事件均失效；目标版本独立编辑不被覆盖；actions preview 候选不复制事件且 confirm 409，只有正式非 preview 重跑才转为 published 并补拷事件。修复 R11-B5-02-R1：`GODOT_ANIMATION_VERIFY_RULE_VERSION` 与 GDScript `RULE_VERSION` 同步升为 `godot-animation-coverage-v3`，`history_inventory` 只读校验新增 v3 证据（actions：`action_details`/`action_event_validation`/`clip_metadata`/`import_fps`，有装备时 `equipment_grip_checks`；equip：`action_events`/`action_details`），旧 v2 manifest 与伪改标 v3 的旧 manifest 均 `recheck_required=true`。新增 3 项回归（`test_round11_batch5.py` +2：equip/actions 时间轴缓存失效与恢复；`test_round8_history_inventory.py` +1：v3 证据门禁），定向 6/6 OK（85.346s）、受影响 R8/R2/R3 旧回归 37 项 OK；完整 `run_tests.sh` → **Ran 298 tests in 807.880s — OK（0 skipped）**，`vue-tsc` 通过、Vite **108 modules / 1.09s**；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`、`UI_SMOKE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；测试辅助修复 `round11_batch5_animation_ui.py` 在选择模板前等待服务端前置条件加载（不降低断言）。原始 GLB/夹具/底账 SHA 未变，证据见 `docs/warfire_asset_studio/evidence/round11_batch5_1/`。
- 第十一轮收尾批次 6（2027-01-01，**R11-B6-01 / R11-B6-02 / R11-B6-03 整改中 / 待监督独立复验，批次 6 未关闭、未进入批次 7**；批次 5（含 5.1）已由监督独立复验正式关闭）：新增 `skeleton_retarget.py` 静姿语义映射（18 核心角色逐角色按静姿世界位置/正交基/父子链/左右 +X 约定/比例校验；重复/缺失/父子链不一致/根嵌套/左右反向/异常比例逐角色给出中文原因并 fail-closed；非核心 34 骨标 `passthrough_undriven`）；校正记录 `axis_correction_matrix`（A=R_s^T·R_t）、身高缩放 1.900→1.800m（0.947368）、髋高缩放残差 0.019631m、接地残差 0.0m、根朝向 0°、迁移规则 `world_delta_conjugation`；新增追加式 GLB 重定向烘焙 `was_retarget_<action>`（原 Running/Walking、贴图、网格、节点、skin、bufferView/accessor 与原始 BIN 前缀逐项校验不变），真实 Godot 4.8 全片段形变证据（Running 1.4152m/1920、Walking 0.7753m/1920、was_retarget_idle 0.0373m/974、was_retarget_walk 0.6460m/1753），FK 证据（idle 0.0191m/2.5°；walk 0.3691m/25.0°、左右脚反相、最低趾 −1.7mm）；新增 `retarget_preview` job（**候选预览版本 state=candidate，latest/pointer 不变，不发布**；相同请求候选缓存命中）、`GET /api/assets/{id}/retarget`、`PUT /api/assets/{id}/retarget/mapping`（revision CAS + 缺 revision 409 + 陈旧 revision 409；记录绑定 asset_version/GLB SHA/bytes/源骨集合哈希/模板/规则/校正版本，内容或版本变化即 stale 并阻断 job）、`retarget_preview_precondition` 共用门禁（无映射/失效/阻断骨架/不支持动作 409 不建 job）；AnimationView 左侧动作库新增“异构骨架适配”面板（18/18 映射、missing/stale/current/blocked、34 透传骨分类、校正/接地摘要、逐角色阻断原因、保存映射、idle/walk 重定向预览、候选“预览候选（未发布）”信息、Three.js 真实播放候选 `was_retarget_walk`（时间推进、非根旋转 3.32°）、退出候选保留原 Walking 可播放；缺前臂负例禁用标准动作并保留原片段播放）。新增 `test_round11_batch6.py` 4 项（真实 Godot，13.086s OK）+ 真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK` + 真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`；完整 `run_tests.sh` → **Ran 302 tests in 855.316s — OK（0 skipped）**，`vue-tsc` 通过、Vite **108 modules / 1.62s**；既有 298 项全部保留 + 4 项新回归；原始 52 骨 GLB 与用户 GLB/夹具/底账 SHA 未变；证据见 `docs/warfire_asset_studio/evidence/round11_batch6/`。
- 第十一轮收尾批次 6.1（2027-01-01，**R11-B6-01 / R11-B6-02 / R11-B6-03 仍为整改中 / 待监督独立复验，批次 6 未关闭、未进入批次 7**）：修复监督复验三项阻断——① 校正落地（R11-B6-01-R1/R11-B6-02-R1）：`bake_retarget_preview()` 追加 **WAS_RetargetCorrection** 根节点（scale=0.947368、ground_offset→translation、root_yaw→rotation；原 nodes/meshes/skins/bufferViews/accessors/BIN 前缀不变，仅追加 1 个校正节点），每个 `was_retarget_*` 追加 translation/scale（root_yaw 非零再加 rotation）通道；`_mesh_y_bounds()` 改为世界空间、`_motion_metrics()` 改在校正后骨架计算；`validate_preview_metrics()` 新增校正落地门禁；Godot verify 新增 skeleton_global_scale / hips_global_rest_y_m / skinned_mesh_world_height_m 并由 pipeline 强校验；实际候选：preview 高度 1.799999m、hips 世界 Y 0.907030m、Godot 实测 scale 0.947368 / height 1.799999m / hips 0.907031m、Three.js 实测 modelWorldHeight=1.8 / rootWorldY=0.907031；候选 SHA-256 8f754f11…、4,771,132 bytes；mapping_sha256 保持 e6c200f7…；原 Running/Walking、贴图、原节点/网格/skin、BIN 前缀保持，Godot 4 片段形变全部 passed；② retry 门禁（R11-B6-03-R1）：`batch.retry_precondition()` 对 `retarget_preview` 调用 `retarget_preview_precondition()`（missing/stale/blocked/action_unsupported/source_not_skinned 均在重新排队前 409，不改 state/attempt、不建 job）；③ 候选时间轴隔离（R11-B6-03-R2）：AnimationView 候选预览期间事件区只读（新增/字段/下拉/删除/保存禁用 + 只读提示），`PUT /timeline` 对版本不拥有的片段（如 v0001 上的 was_retarget_walk）返回 409 `timeline_action_not_found`；退出候选后原 Walking 事件编辑保存恢复（revision 1）。监督探针等价复跑：correction_application_probe 6/6 checks true、retarget_retry_gate_probe shared_retry_precondition=retarget_mapping_missing / retry_api 409 / attempt 1→1、candidate_timeline_target_probe PUT 409 / events=[]。定向 `test_round11_batch6.py` 6/6 OK（21.189s）、完整 `run_tests.sh` → **Ran 304 tests in 867.042s — OK（0 skipped）**（既有 302 项全部保留 + 2 项新回归），`vue-tsc` 通过、Vite **108 modules / 1.48s**；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`、真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`、`UI_SMOKE_OK` 及受影响回归通过；原始 GLB/夹具/底账 SHA 未变；证据见 `docs/warfire_asset_studio/evidence/round11_batch6_1/`。
- 第十一轮收尾批次 6.2（2027-01-01，**R11-B6-01、R11-B6-02 已由监督独立复验通过并关闭；R11-B6-03 仍为整改中 / 待监督独立复验，批次 6 未关闭、未进入批次 7**）：修复 R11-B6-03-R1 残留——批次 6.1 的 `batch.retry_precondition()` 在共享 latest/source_version_superseded 检查之前就调用 retarget 专用门禁并提前返回，且 retarget_preview 未按受门禁写任务处理。现将 retarget_preview 纳入 `preconditioned` 受门禁写任务：资产存在 → busy(asset_version_busy) → **latest/source_version_superseded** → retarget_preview_precondition()；当冻结 source_version 与 latest 不一致时返回 `source_version_superseded`（recovery=/library），POST retry 409 + X-WAS-Precondition-Code、attempt/state 不变、jobs 不变、无新版本/指针/缓存；当前版本保持 missing→retarget_mapping_missing、stale→retarget_mapping_stale、blocked→retarget_mapping_blocked、不支持动作→retarget_action_unsupported 与有效映射 200 重试 passed。监督 retarget_retry_superseded_probe 等价复跑：latest v0002 后 shared_retry_precondition={ok:false, code:source_version_superseded}、retry_api 409、attempt 1→1、state failed、jobs 2→2、无 v0003；既有 retry_gate / correction / candidate_timeline 探针保持通过。`test_round11_batch6.py` 6→7 项（新增 superseded 回归）定向 7/7 OK（22.083s）；完整 `run_tests.sh` → **Ran 305 tests in 881.757s — OK（0 skipped）**（既有 304 项全部保留 + 1 项新回归），`vue-tsc` 通过、Vite **108 modules / 1.40s**；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`、真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`、`UI_SMOKE_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变；R11-B6-01/B6-02 已关闭能力与 R11-B6-03-R2 候选时间轴隔离保持；证据见 `docs/warfire_asset_studio/evidence/round11_batch6_2/`。
- 历史第十一轮收尾批次 5 自测（后续监督复验：R11-B5-03 通过并关闭；R11-B5-01、R11-B5-02 转入批次 5.1 继续整改，批次 5 仍不关闭；2027-01-01，批次 4 已由监督独立复验正式关闭）：`templates.json` 12 个标准人形动作全部标为 `basic_placeholder` 基础/占位并补握点/脚滑/循环/事件/装备/局限质量表与 `action_quality_policy`（脚滑硬阈值保持 null，不自造门禁）；动作 manifest/Godot 结果补齐 `action_details` 质量元数据、`action_validation`、`action_event_validation`、`clip_metadata`、socket 切换逐帧校验与装备握点/脱手指标；`equip`/`actions` 派生保留手写 timeline 事件；真实 Chrome v0004 多选 5 动作→试播 elbow_test→应用→重开 7 片段齐全、手工片段/事件保留；真实 Mac baseline 12 动作 + 0.72 尺度副本（仅尺度验证）Godot 实测握点帧对齐漂移 ≤1.9e-6m、draw_weapon 13/13 帧 switch 误差 1.79e-7/切换后脱离 1.7467m；60Hz 插值漂移（ranged_attack≈0.308m、build≈0.169m、attack≈0.075m 等）明确保留为占位质量局限。**原地预览**已实现为仅 Three.js 内存预览：受控根位移夹具关闭时根水平位移 1.000000m、开启后 0.000000m 且非根旋转 60.1852° 保持不变，源 GLB/job/版本/latest 均不变；**双手约束**明确不支持：机器可读 capability=false、UI 控件禁用并显示原因、API/batch/pipeline 409 `two_handed_constraint_unsupported`。定向新回归 2/2 + P6 draw_weapon 1/1 OK（36.115s）；完整 **Ran 295 tests in 751.118s — OK（0 skipped）**，Vite **108 modules / 1.19s**；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`、Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`、`UI_SMOKE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`；独立剑鞘/独立体型等缺样边界保持。
- 历史第十一轮收尾批次 4.2（监督复验通过并关闭，2027-01-01）：修复 4.0 已落库高把握未确认草稿在 4.1 公共前置被当作 `ready` 的跨版本绕过。`PREBIND_RULE_VERSION` 升为 `rig-prebind-gate-v2`；`validate_draft_for_binding` 不再信任持久化 `assessment.can_bind`，基于服务端 markers/probe/options/views/确认字段按当前规则重算并校验真实确认证据与 provenance；旧未确认草稿 409 `prebind_confirmation_required`（`jobs_delta=0`，无 Blender/版本/指针），字段矛盾/缺失/未知规则版本 409 `prebind_provenance_conflict`，旧已确认草稿重验通过后真实 Blender/Godot 发布且 result/manifest 记录 v2、`user_confirmed=true/auto_accepted=false/views_reviewed`；v1 旧缓存键失效。新增 4 项回归后定向 **15/15 OK（43.981s）**、完整 **Ran 293 tests in 729.428s — OK（0 skipped）**。监督 4.2 复验：定向 15/42.658s、完整 293/744.950s OK、0 skipped、真实 Chrome/Mac 通过。
- 历史第十一轮收尾批次 4.1（2027-01-01，R11-B4-01 已由监督复验关闭；**R11-B4-02 / R11-B4-03 整改中 / 待监督独立复验，批次 4 暂不关闭**）：修复独立复验阻断的无骨架无草稿单件 API、批量预检/执行与默认 UI“保存绑定”绕过；统一 `binding_draft_gate`，无草稿/未确认/取消/版本或 SHA 失配在 job/Blender 前 409；批量无骨架 rig-create 直接 blocked，不调用嵌套 rig；`resolve_draft_for_pipeline` 保留 `user_confirmed=false` 不再伪造确认，`auto_accepted` 恒为 false；RiggingView 默认“保存绑定”先打开“待人工确认”校准遮罩，必须勾选并点击“确认标记并绑定”；公共 PUT 缺/过期 revision 均 409，DB 条件更新保证并发只有一个胜者。新增/更新回归后完整 **Ran 289 tests in 923.759s — OK（0 skipped）**。
- 批次 4 已由监督独立复验正式关闭：R11-B4-01 可复跑正侧双视图/96 观测基准、R11-B4-02 绑前确认门禁与 R11-B4-03 回归均通过并关闭；R11-B4-01 仅作工程基线，96 观测为 8 个样本行×12 核心关节（包含同源 static/rig、texture/white 成对样本），不是 96 个独立人体；按 `same_source_group` 去重后 P95 与报告值不同。试行参考线仍 `provisional_reference_not_a_gate`、`hard_gate_applied=false`。
- 监督已关闭真实测试资产治理批次 3：**R11-B3-02 已通过独立复验并关闭，批次 3 正式关闭**；批次 3.1 的 `R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2` 保持关闭；批次 2/2.1、R11-B2-01/R11-B2-02、R10-18-R1/R10-19、R10-02/R10-03/R10-11/R10-13/R10-17 保持关闭。真实底账仍为 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`，9 份文件来源/授权仍 `missing`，不因批次 4 代码工作解除。当前工作树未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- **R9-01/R9-02 与 R9-03/R9-04/R9-05 的既有实现和回归保留、不回退**；R9-03/R9-04/R9-05 已由监督关闭。R8/R7 已关闭历史记录保留不重开。
- **R10-18-R1 终态边界**：真正多 armature/union joint 无法由单 record 覆盖的组合 GLB 仍是终态产物（`rest_metadata=missing`），只能预览与验收，禁止再作为 `rig`/`bone_edit`/`equip`/`actions`/`action`/`weight_edit`/`mesh_repair` 派生源；同一 armature 的多 skin（相同 joint 集或其子集）不再误判终态，metadata-free 时进入 infer/recovery 的 `estimated=true/pending` 候选并需人工确认。
- **保留边界**：方案 A 显式拒绝任意 n≥1 的 `JOINTS_n/WEIGHTS_n`；真实 Blender 4.3.2 未实机；未调用收费 API/长时大批量压测；历史旧版本仅做只读清单、不自动删除/覆盖；R4-06 对外分发、公证与正式许可合规按内部使用范围暂缓；ad-hoc 签名包仅本机内部使用；正式复杂美术人工审核与 Tauri 桌面逐按钮人工验收仍未执行。
- 架构依据：[ADR-0028](../../docs/adr/0028-lightweight-warfire-asset-studio.md)；证据与残余见 [开发进度](../../docs/warfire_asset_studio/PROGRESS.md)、[QA 结果](../../docs/warfire_asset_studio/QA_RESULTS.md)、[打包说明](../../docs/warfire_asset_studio/PACKAGING.md) 与 `.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`。

## 目录

```text
apps/warfire_asset_studio/
  backend/       FastAPI + WebSocket + SQLite + Blender 适配器 + CLI
  frontend/      Vue 3 + TypeScript + Three.js 工作台
  src-tauri/     Tauri 2 桌面壳与本地 sidecar 进程管理
  resources/     配置化模板/动作库
  scripts/       本地启动、测试与打包入口
  tests/         Chrome/Selenium CDP 真实 UI 冒烟
```

## 运行前准备

需要本机存在以下共享工具（默认路径可被环境变量覆盖）：

- Python 3.13 + 应用隔离虚拟环境 `backend/.venv`
- Node.js 24 + `frontend/node_modules`
- Rust/Cargo 与 `cargo-tauri` 2.x（仅桌面壳构建需要）
- Blender 5.3.1：`/Applications/Blender.app/Contents/MacOS/Blender`
- Godot 4.8：`/Applications/Godot.app/Contents/MacOS/Godot`

首次初始化：

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
python3 -m venv apps/warfire_asset_studio/backend/.venv
apps/warfire_asset_studio/backend/.venv/bin/pip install -r apps/warfire_asset_studio/backend/requirements.lock
npm --prefix apps/warfire_asset_studio/frontend ci
```

> 不安装 TRELLIS.2、UniRig 或 Kimodo 权重；UniRig/Kimodo 仅做兼容性探测，当前使用标准模板 + Blender 自动权重免费降级。

## 启动方式

### 1. 开发模式（两个终端）

```bash
# 终端 A：本地 API（127.0.0.1:8770，会话令牌 was-dev-token）
apps/warfire_asset_studio/scripts/run_backend.sh

# 终端 B：Vue/Vite（127.0.0.1:1420）
apps/warfire_asset_studio/scripts/run_frontend.sh
```

### 2. 桌面 App（免安装）

```bash
# debug：构建开发调试用 .app
apps/warfire_asset_studio/scripts/build_app.sh debug
# release：构建并发布默认可双击交付物
apps/warfire_asset_studio/scripts/build_app.sh release
```

`release` 完成后，在 Finder 中直接双击 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app` 即可使用。`debug` 产物仍位于 `apps/warfire_asset_studio/src-tauri/target/debug/bundle/macos/Warfire Asset Studio.app`，Tauri 的 release 构建中间产物保留在 `src-tauri/target/release/bundle/macos/`。桌面壳只启动一个本地 Python sidecar；关闭窗口时弹出确认框，可选择“后台继续运行”或“终止任务并退出”。

### 3. CLI（独立于 Codex 与 GUI）

```bash
apps/warfire_asset_studio/scripts/warfire-asset-studio --help
apps/warfire_asset_studio/scripts/warfire-asset-studio probe
apps/warfire_asset_studio/scripts/warfire-asset-studio import WarfireAssetStudio/examples/mannequin_static.glb --kind humanoid --name 埃及人形
apps/warfire_asset_studio/scripts/warfire-asset-studio run <asset_id> rig
apps/warfire_asset_studio/scripts/warfire-asset-studio verify-godot <asset_id>
```

## 验证

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
# 后端全量 unittest + 前端类型检查/生产构建
apps/warfire_asset_studio/scripts/run_tests.sh

# 真实浏览器 UI 冒烟（独立临时工作区/端口，不污染开发工作区）
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/ui_smoke.py

# 前端整改专项（480px/浅色/生命周期/一次性 WebSocket 票据/版本回滚/Settings 错误）
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/frontend_remediation_ui.py

# P6 验收缺口专项（多文件导入/减面修复/权重笔刷/收剑烘焙/拼版切分/四窗）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/p6_remediation_ui.py

# 5 标签×20 次 JS 堆 / 进程组 RSS / 切换延迟 / 生命周期探针
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/memory_probe.py

# 处理链路性能探针（真实 Blender/Godot 渲染与组合）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/performance_probe.py

# 可访问性回归（对比度/焦点陷阱/inert/快捷键/Toast/键盘/语义 tab）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/a11y_ui.py

# Generation 上传/分组与拆并竞态专项
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/generation_ui_regression.py

# 打包、安装回滚、Cargo 许可与源码/包一致性回归
python3 apps/warfire_asset_studio/tests/package_install_rollback.py
PATH="$HOME/.cargo/bin:$PATH" python3 apps/warfire_asset_studio/tests/package_sbom_licenses.py
python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test
python3 apps/warfire_asset_studio/tests/package_source_sync.py
python3 -m unittest discover -s apps/warfire_asset_studio/backend/tests -p 'test_round9_portable_app_delivery.py' -v

# Tauri Rust 单元测试
PATH="$HOME/.cargo/bin:$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" \
  cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml
```


最新第十一轮收尾批次 11 自测基线（2027-01-02，R11-B11-01/B11-02/B11-03 整改中 / 待监督独立复验，批次 11 不关闭；批次 10、批次 9、批次 8、批次 7（含 7.1）已由监督独立复验通过并关闭）：完整 run_tests.sh → Ran 321 tests in 889.876s — OK（0 skipped）；vue-tsc --noEmit 通过，Vite 110 modules / built in 1.11s；`test_round11_batch11.py` 3/3；Handoff 主 91 项/4 差异、UI 27 项/3 差异、baseline 45/0，101 个交接文件与 12 个旧审计文件只读清单；4+3 差异裁决“保留旧包”，新版本快照 2655 条 SHA-256；Release `WAS_BUNDLE_VERIFY_OK files=2414 macho=98 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK`、strict codesign；R10-19 Blender 任务后 `pycache=0`/digest 不变；源码→Release→安装副本 41/41 与 2414 文件 digest `88c88463…f0b4b5` 一致；证据见 docs/warfire_asset_studio/evidence/round11_batch11/。

历史第十一轮收尾批次 6.2 自测基线（监督后续已关闭批次 6；2027-01-01 当轮快照）：完整 `run_tests.sh` → **Ran 305 tests in 881.757s — OK（0 skipped）**（既有 304 项全部保留 + 1 项 6.2 新回归）；`vue-tsc --noEmit` 通过，Vite **108 modules / 1.40s**；定向 `test_round11_batch6.py` 7/7 OK（22.083s）；监督 retarget_retry_superseded_probe 等价复跑：latest v0002 后 ordinary 对照与 retarget 的 shared_retry_precondition 均 {ok:false, code:source_version_superseded}、retry_api 409、attempt 1→1、state failed、jobs 2→2、无 v0003、latest 仍 v0002；retarget_retry_gate_probe（missing）409 保持、correction_application_probe 6/6 true 保持、candidate_timeline_target_probe 409/events=[] 保持；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`（候选 SHA-256 8f754f11… / 4,771,132 bytes、Godot 0.947368/0.907031/1.799999 保持）；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`、`UI_SMOKE_OK`；原始 GLB/夹具/底账 SHA 未变。

历史第十一轮收尾批次 6.1 自测基线（R11-B6-01/02 后续已由监督独立复验通过并关闭；2027-01-01，当时三项均为整改中 / 待监督独立复验，批次 6 未关闭、未进入批次 7）：完整 `run_tests.sh` → **Ran 304 tests in 867.042s — OK（0 skipped）**（既有 302 项全部保留 + 2 项 6.1 新回归）；`vue-tsc --noEmit` 通过，Vite **108 modules / 1.48s**；定向 `test_round11_batch6.py` 6/6 OK（21.189s）；监督原探针等价复跑：correction_application_probe 6/6 true（preview_height 1.799999m、height_scale_applied 0.947368、preview_hips_y 0.907030、新片段含 translation+scale 通道）；retarget_retry_gate_probe shared_retry=retarget_mapping_missing / retry_api 409 / attempt 1→1；candidate_timeline_target_probe PUT 409 / events=[]；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`（候选 v0002 state=candidate、latest v0001、SHA-256 8f754f11…、4,771,132 bytes、Godot 实测 scale 0.947368 / height 1.799999m / hips 0.907031m、Godot 4 片段形变 passed、保留校验全真）；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`（Three.js modelWorldHeight=1.8 / rootWorldY=0.907031、候选期间时间轴只读且 PUT 409、退出后原 Walking 事件编辑保存 revision 1、缺前臂负例保持）；回归 `UI_SMOKE_OK`、`ROUND11_BATCH5_ANIMATION_UI_OK`、`ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变。

历史第十一轮收尾批次 6 自测基线（批次 6.0，后续由 6.1 修正校正落地/retry 门禁/候选时间轴隔离；2027-01-01，R11-B5-01/02/03 已由监督独立复验关闭；**R11-B6-01/R11-B6-02/R11-B6-03 整改中 / 待监督独立复验，批次 6 未关闭**）：完整 `run_tests.sh` → **Ran 302 tests in 855.316s — OK（0 skipped）**（既有 298 项全部保留 + 4 项 R11-B6 新回归）；`vue-tsc --noEmit` 通过，Vite **108 modules transformed / built in 1.62s**；定向 `test_round11_batch6.py` 4/4 OK（13.086s）；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`（52 骨 18/18 映射、34 透传、candidate v0002 not published、latest v0001、保留校验全真、Godot 4 片段形变、缺前臂 409/jobs_delta=0）；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`（面板 18/18、保存映射、预览候选 v0002 未发布、`was_retarget_walk` 真实 Three.js 播放、缺前臂阻断且原 Walking 可播放）；回归 `UI_SMOKE_OK`、`ROUND11_BATCH5_ANIMATION_UI_OK`、`ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变。

历史第十一轮收尾批次 5.1 自测基线（后续监督复验通过并关闭，批次 5 正式关闭；2027-01-01，R11-B5-03 已由监督独立复验通过并关闭；R11-B5-01/R11-B5-02 仍为整改中 / 待监督独立复验，批次 5 不关闭、暂不进入批次 6）：完整 `run_tests.sh` → **Ran 298 tests in 807.880s — OK（0 skipped）**（既有 295 项全部保留 + 3 项 R11-B5.1 新回归）；`vue-tsc --noEmit` 通过，Vite **108 modules transformed / built in 1.09s**；定向 `test_round11_batch5.py`（4）+ `test_round8_history_inventory.py`（2）→ **6/6 OK（85.346s）**，`test_round8_actions_preserve.py` + `test_round8_animation_gate.py` → 15/15 OK（162.366s），`test_round2_core.py` + `test_round3_core.py` → 22/22 OK（18.236s）；监督探针等价复跑（副本，不改 `.supervision/`）：`timeline_cache_probe` E1→E2 后相同 actions 请求 → v0004 / cache_hit=false / 事件 E2；`equip_timeline_cache_probe` → v0003 / cache_hit=false / 事件 E2；`history_inventory_legacy_probe` → current_rule_version=v3 / recheck_required=true；`preview_candidate_timeline_probe` 候选无事件、confirm 409、状态保持 candidate（正式重跑补拷事件由新回归断言）；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`（baseline 12 动作 + 0.72 尺度副本；`godot.rule_version=v3`，握点帧对齐漂移 ≤1.9e-6m、draw_weapon 13/13 帧烘焙误差 1.79e-7、结束后 hand.R 脱离 1.7467m）与 `ROUND11_BATCH2_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`（v0004、7 片段、原地预览 1.0→0.0m、非根旋转 60.1852° 保持）、`UI_SMOKE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 GLB/夹具/底账 SHA 未变。

历史第十一轮收尾批次 5 自测基线（后续监督复验：R11-B5-03 通过并关闭；R11-B5-01/R11-B5-02 转入批次 5.1；2027-01-01，批次 4 已由监督独立复验正式关闭）：完整 `run_tests.sh` → **Ran 295 tests in 751.118s — OK（0 skipped）**（既有 293 项全部保留 + 2 项 R11-B5 新回归）；Vue typecheck/Vite **108 modules / 1.19s**；定向 `test_round11_batch5.py` + P6 draw_weapon **3/3 OK（36.115s）**；真实 Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`（动作库多选 5→试播 elbow_test→应用 v0004→重开 7 片段；原地预览关闭 1.000000m/开启 0.000000m、非根旋转 60.1852° 保留、源 SHA/job/版本不变；双手约束禁用并显示原因）；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`（baseline 12 动作 + 0.72 尺度副本，draw_weapon 13/13 帧烘焙误差 1.79e-7、切换后 hand.R 脱离 1.7467m、hand.R 握点帧对齐漂移 ≤1.9e-6m，60Hz 插值漂移作为占位质量局限记录）；`ROUND11_BATCH2_REAL_PROBE_OK`；既有 Chrome `UI_SMOKE_OK`、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 GLB/夹具/底账 SHA 未变。

历史第十一轮收尾批次 4.2 自测基线（监督复验通过并关闭，2027-01-01）：完整 `run_tests.sh` → **Ran 293 tests in 729.428s — OK（0 skipped）**（既有 289 项全部保留 + 4 项 R11-B4.2 新回归）；Vue typecheck/Vite **108 modules / 1.15s**；定向 `test_round11_batch4.py` **15/15 OK（43.981s）**；监督原探针 `legacy_draft_probe`：4.0 落库旧未确认草稿在修复前 4.1 快照为 `operation_precondition.ok=true` / POST 200 / jobs 0→1，当前工作树为 `ok=false/prebind_confirmation_required` / POST 409 / jobs 0→0 / latest 保持 v0001 且无版本/指针；旧已确认草稿重验后真实绑定记录 v2、`user_confirmed=true/auto_accepted=false`；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`、真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`；原始 GLB/底账 SHA 未变。

历史第十一轮收尾批次 4.1 自测基线（2027-01-01，R11-B4-01 已由监督关闭；R11-B4-02/R11-B4-03 整改中 / 待监督独立复验）：完整 `run_tests.sh` → **Ran 289 tests in 923.759s — OK（0 skipped）**（既有 286 项全部保留 + 3 项 R11-B4.1 新回归）；Vue typecheck/Vite **108 modules / 1.47s**；定向 `test_round11_batch4.py` **11/11 OK（41.162s）**；监督原探针 `auto_bind_probe` 409/无 job、`batch_auto_probe` blocked/409/无 job、`prebind_gate_probe` 409/无 job、`draft_provenance_probe` 409/保持 user_confirmed=false、`revision_probe` 缺省拒绝；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`（默认“保存绑定”先打开可审阅遮罩、“待人工确认”，勾选确认后才真实 `v0001→v0002`）；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`、既有 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK`；原始 GLB/底账 SHA 未变。

历史第十一轮收尾批次 4 自测基线（后续监督结论：R11-B4-01 通过关闭；R11-B4-02/03 转批次 4.1；2027-01-01，R11-B4-01/R11-B4-02/R11-B4-03 整改中 / 待监督独立复验）：完整 `run_tests.sh` → **Ran 286 tests in 698.486s — OK（0 skipped）**（既有 278 项全部保留 + 8 项 R11-B4 新回归）；`vue-tsc` 通过，Vite build **108 modules / 1.16s**；真实基准 `RIG_CALIBRATION_BASELINE_OK`（9 样本/96 观测；median 2.256171% 身高、P95 5.362349%；硬门禁 applied=false）；定向后端新回归 `Ran 8 tests in 22.129s — OK`；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`（正背视图镜像、轮廓+标记、左右冲突阻断、撤销/重做、取消回预览、低把握中文原因、未确认禁用、核对确认后真实 Blender 5.3.1 + Godot 4.8 `v0001→v0002`、1440×849/480×849/浅色、0 browser error）；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`；既有 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK`；用户原始 GLB 与资源底账 SHA 未变。批次 3 已由监督独立复验正式关闭，缺样边界保持。

历史第十一轮收尾批次 3.2 自测基线（监督已独立复验通过并关闭批次 3）：（2027-01-01，R11-B3-02 整改中 / 待监督独立复验，批次 3 不关闭）：完整 `run_tests.sh` → **`Ran 278 tests in 704.880s — OK`（0 skipped）**（255 项基线 + 23 项治理/3.2 回归）；`vue-tsc` 通过，Vite build **108 modules / 1.54s**；真实服务端绑定诊断探针 `ROUND11_BATCH3_2_REAL_BINDING_DIAGNOSIS_OK`（`mannequin_rig.glb` 既有蒙皮验证 + `mannequin_static.glb` 临时真实绑定，均生成 `binddiag_*` 服务端记录、报告 SHA 可核验、源 GLB SHA 前后不变、未产生版本/指针）；监督 `binding_provenance_probe`：旧快照伪造诊断 `coverage_ready` → 当前伪造请求被忽略并返回 `sample_diagnostic_missing/coverage_eligible=false`；`version_action_probe`/`refresh_probe`/`logic_probe`/`delivery_purpose_probe`/`ui_gap_probe` 复跑通过；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`（Blender 5.3.1 + Godot 4.8，普通资产未误伤）；真实 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK`（真实绑定诊断成功后 `coverage_ready`、失败诊断保持阻断且保存禁用、既有登记/取消/移除标签恢复）、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`UI_SMOKE_OK`（18 屏/0 error）；底账 9 路径/7 唯一 SHA/2 对重复/0 可计入覆盖、9/9 验收类别缺样阻塞、3 项诊断保留（来源/授权缺失，`delivery_ready=false`）；用户两份原 GLB SHA-256 仍为 `31ba6714…efe8` / `22699fb8…1291`。**R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2 已由监督复验通过；R11-B3-02 仍为整改中/待监督独立复验，批次 3 不关闭**。

最新第十轮最终复验基线（2026-12-29，监督独立验证）：全量后端 **`Ran 231 tests in 675.288s — OK`**（0 FAIL/ERROR/skipped）；`vue-tsc` 通过，Vite build **103 modules / 1.13s**；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（`v0002 → v0003 → v0004 → v0005`，未动端点/共享间隙 0.0m，`elbow_test`/`idle` 两段均通过）；真实 Chrome 的骨骼编辑、姿态/IK、legacy 确认、厚模型吸附、设置页与 18 屏 UI smoke 全部通过，0 browser error；用户两份 GLB SHA 未变。打包基线为 `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`、Tauri 85.46 MiB/磁盘 92M、`WAS_RELOCATED_SMOKE_OK`、dist/可选安装副本严格签名与 `package_verify --smoke` 通过、源码→dist→已安装后端 **35/35** 同步；安装版 `/api/health` 返回 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`。当前仍有 R10-02/R10-03/R10-11/R10-13/R10-17/R10-18 为**整改中/待监督独立复验**，不替代监督签收。本次整改重建（未 commit）：`run_tests.sh` → **Ran 231 tests in 708.045s — OK**（0 skipped）；前端 Vite build 103 modules / 3.49s；真实 Blender 5.3.1 + Godot 4.8 往返与真实 Chrome 全组（含 18 屏 `UI_SMOKE_OK`、组合终态边界提示）通过、0 browser error；Release `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`、dist/安装副本 strict codesign、双 `package_verify --smoke`、源码→dist→安装 **35/35** 通过；安装版 App PID 87558 / backend PID 87579 / `127.0.0.1:53707`，`/api/health` `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`。

## macOS 免安装 .app 与可选安装

```bash
# 默认：构建 release 并把完整 .app 发布到固定交付位置
apps/warfire_asset_studio/scripts/build_app.sh release
# 可选：安装已构建版本到 ~/Applications（也可用于升级/回滚）
apps/warfire_asset_studio/scripts/install_app.sh
# 可选：只安装已经通过严格签名验证的 release 包
apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build
```

- **默认交付物**：`apps/warfire_asset_studio/dist/Warfire Asset Studio.app`。`build_app.sh release` 在原构建通过 `package_verify --smoke` 与严格验签后，用 `ditto` 在同盘暂存副本上再次验包和验签，再原子发布到该固定位置；Tauri 的 `src-tauri/target/release/bundle/macos/Warfire Asset Studio.app` 仅作为构建中间产物保留。
- **直接使用**：在 Finder 中直接双击 `dist/Warfire Asset Studio.app` 即可启动完整 UI 与内置后端，不需要 zip/dmg、解压、安装器或终端命令。
- **数据与只读 App**：打包后的 App 默认使用 `~/Library/Application Support/Warfire Asset Studio/workspace` 保存 SQLite、资产版本、任务和日志；App 本体只读，启动和运行都不要求写自身目录。整个 `.app` 可复制到其它本地目录直接运行，不依赖仓库路径、`~/Applications` 或 `.venv`。开发脚本的工作区仍是仓库内 `build/warfire_asset_studio_workspace/`。
- **可选安装与回滚**：`install_app.sh` 仅用于可选的安装、升级或回滚到 `~/Applications/Warfire Asset Studio.app`；升级时旧版本保留为 `~/Applications/Warfire Asset Studio.app.previous`。默认交付无需执行该脚本。
- **分发边界**：当前是内部 ad-hoc 签名包。经由网络下载或跨机器传输后，macOS 可能附加 quarantine 并触发 Gatekeeper 阻止直接打开；对外正式分发仍需 Developer ID 签名与 Apple 公证，本阶段暂缓。这不影响本机本地构建及内部直接双击运行。
- **搬迁验收**：统一重建验收时，应把该 App 复制到全新的临时用户目录或 `~/Downloads`，在 Finder 中实际双击启动，确认完整 UI 加载、内置后端 `/api/health` 返回 `ok=true`，且不依赖仓库、`~/Applications` 或 `.venv`。
- **自包含运行时**：`.app` 内置 pinned python-build-standalone（CPython 3.13.18，release 20261215）及 24 个固定哈希 wheel；不再携带 `.venv`、`pyvenv.cfg`、测试或 `__pycache__`，也不依赖 `/opt/homebrew` 的 Python framework/dylib。精确 URL、SHA-256、许可证、SBOM 与锁文件位于 bundle 的 `Contents/Resources/was/package-locks/`、`SBOM.spdx.json`、`THIRD_PARTY_NOTICES.md` 与 `licenses/`。
- **构建即验签**：`build_app.sh` 先按 Mach-O 嵌套二进制由内到外 ad-hoc 签名，再执行 `codesign --verify --deep --strict`；发布到 `dist` 前还会复核副本。`install_app.sh` 对源包、临时安装副本和最终安装副本都强制验签，任何失败都会回滚旧版本，绝不使用 `|| true`。
- **进程清理**：安装/升级只清理经确认的旧 Warfire Asset Studio 后端（PPID=1、已安装 bundle 内后端或 Tauri App 子进程），不会按模糊 Python 名误杀其它进程；sidecar 令牌只通过环境变量传递，不进入命令行或日志。`package_cleanup.py` 可按 workspace/orphans/installed 范围复核并输出残留检查。
- 回滚：重新运行可选的安装脚本会把旧 `.app` 保留为 `~/Applications/Warfire Asset Studio.app.previous`；工作区数据独立，不随 App 升级覆盖。详细打包与安全说明见 [PACKAGING.md](../../docs/warfire_asset_studio/PACKAGING.md)。

## AI 建模与费用约束

- 默认模式固定为**本地模拟**，不会发起网络请求、不会上传参考图、不会产生费用；模拟结果明确带 `simulated_generation` 标签并进入待人工审核库。
- 付费边界固定为**参考图 → 静态 GLB**：至少上传 1 张参考图，纯文字生成、绑骨、动画、重渲染等操作均不会进入付费请求；Ark 支持 1–5 张有序参考图并附带提示词。
- 真实 Ark Hyper3D Gen2 调用默认关闭：仅在运行环境设置 `WAS_ALLOW_PAID_GENERATION=1`、提供 `ARK_API_KEY`（只从环境变量读取）、并在一批一次的用户确认清单中明确确认后才可能进入真实传输；密钥绝不写入仓库、SQLite、事件或日志。接入点可用 `WAS_ARK_ENDPOINT_ID` 覆盖，默认值记录在 `resources/generation_providers.json`。
- Ark 请求遵循 `POST /api/v3/contents/generations/tasks` 的 `model + content(text + image_url[])` 结构。参考图既可从本地上传，也可通过“添加 HTTPS 图片 URL”录入：后端只下载公网 HTTPS 地址（拒绝回环/私网、20MB 上限、无凭据转发）并保留本地副本，真实 Ark 请求优先直接使用该原始 `image_url`，与官方图生示例一致；本地上传才回退 `data:` URL 且标记上传格式待实测。查询固定使用配置的 HTTPS API 源与任务 ID，结果 GLB 下载不携带 Ark Bearer、仅允许 HTTPS 公网地址并限制大小；开发/自动测试不执行真实计费调用。

真实 Ark 仅用于用户在界面中主动确认的单次图生静态 GLB。凭据只能由用户在本次终端进程中无回显输入，并通过直接启动 App 可执行文件传给主进程；不要把值写入仓库、脚本、SQLite、日志或 `launchctl setenv`（后者会把密钥扩散到其它 GUI 进程）。Rust sidecar 只把必要凭据传给后端主进程，后端启动 Blender/Godot 前会按白名单剥离敏感变量：

```bash
read -rs ARK_API_KEY  # 在当前终端无回显输入；不要写进仓库、日志或 SQLite
export ARK_API_KEY
export WAS_ALLOW_PAID_GENERATION=1
"apps/warfire_asset_studio/dist/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio"
```

即使环境门槛满足，界面仍默认选择“本地模拟”；只有用户在确认清单中切换“真实付费调用”并再次确认后才会提交。任何开发/自动测试命令都不能设置上述闸门，也不能发起真实计费请求。
- 真实 Ark/fal 单件调用在开发与自动测试期间禁止执行；本仓库测试只验证模拟传输、幂等、超时未知、重启查询、下载恢复和闸门，不声称真实付费链路已实测。

## 环境变量

| 变量 | 说明 | 默认 |
|---|---|---|
| `WAS_BLENDER_PATH` | Blender 可执行文件 | `/Applications/Blender.app/Contents/MacOS/Blender` |
| `WAS_GODOT_PATH` | Godot 可执行文件 | `/Applications/Godot.app/Contents/MacOS/Godot` |
| `WAS_PORT` | 开发 API 端口 | `8770` |
| `WAS_API_TOKEN` | 本地会话令牌（桌面 sidecar 通过环境变量传入高强度随机值，不走命令行参数） | 开发脚本 `run_backend.sh` 中 `was-dev-token` |
| `WAS_WORKSPACE` | 开发脚本工作区目录；打包 App 默认使用系统应用支持目录 | `<repo>/build/warfire_asset_studio_workspace` |
| `WAS_ALLOWED_ORIGINS` | 允许的本地前端 Origin，逗号分隔 | loopback + Tauri origins |

## 工作区与安全边界

- 开发脚本默认工作区在仓库 `build/warfire_asset_studio_workspace/`（被 `.gitignore` 忽略）；打包 App 默认使用 `~/Library/Application Support/Warfire Asset Studio/workspace`，且 App 本体只读、不写自身目录。
- 原始导入 GLB 复制到 `assets/{asset_id}/source/` 并只读保留；所有派生版本写入 `versions/{asset_id}/{version}/`，失败输出隔离在 `jobs/{job_id}/` 或 `quarantine/`，不覆盖历史文件。批量“首件预览”只写 `candidate`，不改变 `latest_version` 或 `published/current.json`；正式执行才复用候选并发布。
- 本地服务仅绑定 `127.0.0.1`，`GET /api/health` 公开且只返回非敏感版本信息，其余 API 都要求 Bearer 会话令牌。WebSocket 先通过鉴权 API `POST /api/ws/ticket` 获取 30 秒一次性票据，再连接 `/api/ws?ticket=...`，不把长期令牌放入 URL；仍校验 Origin。
- 版本管理 API：`POST /api/assets/{asset_id}/versions/{version}/promote` 与 `/rollback` 仅切换既有不可变版本的当前指针并写入 `version_audit_events`，不覆盖历史 GLB/manifest。
- **成本约束**：只有用户主动发起的“参考图 → 静态 GLB”允许收费 API；开发/自动测试不发出任何真实付费请求。其他处理全部免费本地完成。
- 自动质量检查通过不等于人工美术审核通过；未同时通过两者的资产不得进入正式 Godot 资源目录。

## 常见问题

- **端口被占用**：`WAS_PORT=8771 apps/warfire_asset_studio/scripts/run_backend.sh`，前端同步设置 `WAS_PORT=8771`。
- **前端显示离线**：确认后端已打印 `WAS_READY`，以及两端的 `WAS_API_TOKEN` 一致。
- **Blender/Godot 未找到**：设置 `WAS_BLENDER_PATH` / `WAS_GODOT_PATH` 后重启后端。
- **已有基线测试失败**：`tools/ci.sh quick` 与旧 `tools/art_pipeline/test_art_pipeline.py` 的既有缺 fixture/numpy 问题记录在 [P0 复用审计](../../docs/warfire_asset_studio/P0_REUSE_AUDIT.md)，不代表本 App 失败。

## 当前已知边界

- UniRig/Kimodo 未配置权重，TRELLIS.2 不在 MacBook 安装；默认使用标准模板 + Blender 自动权重/动作与本地渲染降级。
- 真实付费 Ark/fal 单件调用未实测（需用户当次明确授权）；fal 本地图片上传适配未启用。
- 四足/战象/战车使用明确标记的 `development_fixture` 夹具验证路线；没有使用正式复杂美术 GLB 做人工视觉验收，象鼻自动控制不承诺。
- 上述新功能的自动化验证基于真实 Chrome + 同一 FastAPI/Blender/Godot 链路；批次 10 已完成真实 Tauri `WKWebView` 13 页四布局、通知/术语/键盘/长名称/错误态与 480 抽屉鼠标可达验收；原生目录选择器/OS 下载保存/拖放/关闭确认弹窗逐按钮人工体验仍待负责人在交付版中验收。
- Apple Silicon 使用统一内存；Chrome 沙箱不暴露按进程/GPU 隔离的显存分配，性能探针已记录 JS 堆、Chrome/后端进程组 RSS、切换延迟和四窗 60fps，但未做长时间浸泡或 Retina 2× 全页压力。
- 当前为第十一轮收尾批次 11：R11-B11-01/B11-02/B11-03 整改中 / 待监督独立复验，批次 11 不关闭；批次 10（R11-B10-01/B10-02/B10-03）、批次 9、批次 8、批次 7（含 7.1）已由监督独立复验通过并关闭。交付包/文档/最终门证据见 docs/warfire_asset_studio/evidence/round11_batch11/；旧 WarfireAssetStudio 交接包与旧审计包均保持只读，4+3 清单差异裁决为保留旧包并另建新版本快照；真实底账 9/7/2/0/9 缺样阻塞与 delivery_ready=false、52 骨 Meshy diagnostic_only、12 动作 basic_placeholder 保持。
