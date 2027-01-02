# Warfire Asset Studio V1.0 · 开发进度

> 2026-12-31 · WAS-051 窗口可达性专项修复已完成源码调整。浏览器结果见 QA_RESULTS.md，保留其他交付项的原验收状态。

> **2026-12-29 · 收尾复核**　本轮工作区已有动作多选、模板扩展、前置拦截与说明弹层修改。交付结论与未完成项见独立审计及 STATUS，以下保留原阶段记录。 [审计报告与清单](FINAL_AUDIT.md)

> 唯一进度入口。每个阶段记录实际完成、测试证据、启动方式、已知问题与下一阶段任务；不把计划写成已完成。

- 当前阶段：第十一轮收尾批次 11（交付包一致性与文档）——批次 10（R11-B10-01/B10-02/B10-03）、批次 9、批次 8、批次 7（含 7.1）已由监督独立复验通过并全部关闭；**R11-B11-01/B11-02/B11-03 均为整改中 / 待监督独立复验**，批次 11 暂不关闭；完整 run_tests.sh → Ran 321 tests in 889.876s — OK（0 skipped）；vue-tsc 通过、Vite 110 modules / built in 1.11s；旧交接包 4+3 差异裁决保留旧包，新版本快照 2655 条 SHA-256；Release `WAS_BUNDLE_VERIFY_OK files=2414 bytes=91456554`、R10-19 `pycache=0`、源码→三副本 2414 文件 digest 一致；证据见 evidence/round11_batch11/。
- 最近更新：2027-01-02（批次 11）
- 现行架构：[ADR-0028](../adr/0028-lightweight-warfire-asset-studio.md)
- 复用审计：[P0_REUSE_AUDIT.md](P0_REUSE_AUDIT.md)
- 应用说明：[apps/warfire_asset_studio/README.md](../../apps/warfire_asset_studio/README.md)




## 第十一轮收尾批次 11 状态（2027-01-02，R11-B11-01/B11-02/B11-03 整改中 / 待监督独立复验；批次 11 不关闭）

- 基线：保留批次 0～10 全部未提交改动；批次 10（R11-B10-01/02/03）与更早已由监督独立复验通过并全部关闭；未 commit/push、未改 .supervision/ 或用户原始 GLB；未进入最终正式发布。
- 交付包裁决：只读重算 WarfireAssetStudio 主清单91/4差异、UI 27/3差异、baseline45/0差异（START_CODEX.md、ui/README.md、ui/index.html、ui/checks/acceptance.csv），全部保留旧包，不覆盖旧清单/审计；另建 `delivery/round11-batch11-2027-01-02/` 新版本快照（2655条 SHA-256、源码快照、delivery_manifest.json）；旧下载审计包12文件只读汇总。
- 事实同步：README/STATUS/PROJECT_LOG/PACKAGING/.development/PROGRESS/QA 同步批次 11 状态、R10-19 无 pyc/digest 不变/strict codesign/package_verify 可复验说明、Release bytes/files/Mach-O、321? 以实际全量结果为准：Ran 321 tests in 889.876s — OK（0 skipped）；`ui54_results.csv` 通过15/部分9/未执行30；缺样阻塞与 ad-hoc/未公证边界保持。
- 最终门验证：`build_app.sh release` → `WAS_BUNDLE_VERIFY_OK files=2414 macho=98 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK`；`package_verify --smoke` → bundle digest `88c88463…f0b4b5`/pycache0；源码→Release→临时安装副本后端41/41且App全量2414文件一致；`run_tests.sh` → **Ran 321 tests in 889.876s — OK（0 skipped）**；vue-tsc通过、Vite 110 modules / built in 1.11s；未 commit/push。
- 边界：`delivery_ready=false`（9/7/2/0/9缺样）、52骨diagnostic_only、12动作basic_placeholder；Developer ID/公证/对外分发/正式复杂美术/长时浸泡/Linux/4.3.2/Godot4.7.2未验证；等待监督独立复验。

## 历史第十一轮收尾批次 10 状态（监督后续已复验通过并关闭 R11-B10-01/B10-02/B10-03，批次 10 正式关闭；以下保留当轮自测）

- 基线与状态：在 was-final-audit-batch0 / HEAD `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～9 全部未提交改动；批次 9（R11-B9-01/B9-02/B9-03）与更早已由监督独立复验通过并全部关闭；未 commit/push、未改 .supervision/ 或用户原始 GLB。
- 修复：R11-B10-01 预处理页逐项边界（只读设置/静态旁路、朝向与3D定位禁用原因、真实相机复位、当前版本重检、零孔洞禁用、候选保留/确认应用/缓存候选去误标、纹理人工复核、类型路由、治理加载门禁）；R11-B10-02 通知堆叠暂停/动作/语义/模态还焦、54 术语单一 tooltip/外部点击/Esc/还焦、帮助布局、长名称 elision、模型对比入口、WKWebView 480 交通灯安全区；R11-B10-03 真实 Release 重建、Chrome 聚焦回归、真实 Tauri/WKWebView 52 场景验收。
- 验证：Chrome `ROUND11_BATCH10_UI_OK` 63 张截图/52 布局/0 browser error；WKWebView `ROUND11_BATCH10_WKWEBVIEW_OK` 52 场景/60 张截图/54 术语，WebKit 22626、macOS 27.3.1 arm64；真实相机图差 0.9076→0.0378，480 抽屉真实鼠标打开并导航且与交通灯无重叠；完整 run_tests.sh → **Ran 318 tests in 934.261s — OK（0 skipped）**；vue-tsc 通过、Vite 110 modules / built in 1.58s；UI_SMOKE_OK 18 屏/0 error、A11Y_UI_OK、ROUND11_BATCH2_PRECONDITION_UI_OK、ROUND11_BATCH3_GOVERNANCE_UI_OK、ROUND11_BATCH4_CALIBRATION_UI_OK；Release `WAS_BUNDLE_VERIFY_OK bytes=91456554`/`WAS_RELOCATED_SMOKE_OK`；原始 SHA 未变。
- UI54：`ui54_results.csv` 54 行=通过15/部分9/未执行30（未执行不计通过）；缺样阻塞、delivery_ready=false、52骨 Meshy diagnostic_only、12 动作 basic_placeholder 保持。
- 边界：未做原生文件/下载/拖放全按钮自动化、Developer ID/公证、长时浸泡/Retina 压力、Linux/4.3.2/Godot4.7.2；未调用收费 API/上传/TRELLIS.2；等待监督独立复验。

## 历史第十一轮收尾批次 9 状态（监督后续已复验通过并关闭 R11-B9-01/B9-02/B9-03，批次 9 正式关闭；以下保留当轮自测）

- 基线与状态：保留批次 0～8 全部未提交改动；未 commit/push、未改 .supervision/ 或用户原始 GLB；批次 8（含 R11-B8-01/02/03）、批次 7（含 7.1）已由监督独立复验通过并全部关闭。
- 文件与瓶颈：56MB 建筑 58,814,128B / SHA c2e9cdad… / 1,225,268 顶点 / 2,450,558 三角面；40k 贴图角色 4,274,744B / SHA 31ba6714…；`glb_inspect` 旧路径约 6.4s / 1.67GB 峰值，资产详情重复检查，前端库缩略图/预览重复完整解析，活动静态视图按 damping 每帧重绘，取消加载残留空 renderer。
- 修复：紧凑 memoryview/流式检查 + 打包边计数 + SHA 校验路径/内容 LRU 缓存（峰值约 596MB、冷检约 3.8s、重复大文件导入 0.05s、详情缓存 0.074s）；`api/importer` 流式上传写盘 + 线程检查；`api.ts` 直接 File body；`modelViewCache.ts` 6 视图/384MiB LRU 淘汰（仅非活动，保留草稿/Blob 租约）；`GlbViewer` 仅 needsRender 绘制、失活/隐藏/离屏停 RAF、相机/片段/播放时间恢复、错误/取消释放空 renderer/监听；库 >100k 面跳过缩略 3D（完整原 GLB 预览/Inspect 保留）；`AnimationView` 失活停音频并保留草稿；`store/lifecycle` WebSocket/frame/animation 计数与刷新恢复。
- 验证：`ROUND11_BATCH9_REAL_PROBE_OK` 21/21；五标签 20 切换 avg 23.79ms/max 102.50ms、DOM nodes 3860→3853、JS heap 15.0→14.1MB、RSS 峰值 1858.27MB（含约 816MB headless 空载）、每样本 RAF≤1/audio=0/WS=1、Blob URL 切换不增、缓存淘汰 8 次/resident 6/suspended 9/estimated 77.36MB、隐藏渲染增量 0、动画 audioStops+1/draft eventCount 2/playhead 0.083→0.083/相机 <0.01°、错误/取消/刷新通过；真实 Chrome 1440×849/480px/浅色/加载/错误截图、`UI_SMOKE_OK`（18 屏/0 error）；`test_round11_batch9.py` 5/5；完整 run_tests.sh → Ran 315 tests in 884.746s — OK（0 skipped）；vue-tsc、Vite 109 modules / 1.10s；`READ_ONLY_SHA_OK=True`。
- 边界：不设新产品毫秒/MB 硬门槛；headless Chrome RSS 含空载共享页与软件 WebGL，GPU/VRAM 不可见；56MB/40k 仅只读性能输入，未减面/扁平化；真实底账 9/7/2/0/9 缺样阻塞、delivery_ready=false；52 骨 Meshy diagnostic_only、12 动作 basic_placeholder；未实机 Linux/4.3.2/Godot 4.7.2、未调用收费 API/上传/TRELLIS.2、未做长时浸泡/正式美术/Tauri 原生逐按钮；等待监督独立复验。

> 以下批次 8 及更早章节为历史当轮自测；批次 8、批次 7 后续已由监督独立复验通过并全部关闭。

## 第十一轮收尾批次 8 状态（2027-01-02；监督后续已复验通过并关闭 R11-B8-01/B8-02/B8-03，批次 8 正式关闭）

- 基线与状态：保留批次 0～7.1 全部未提交改动；未 commit/push、未改 .supervision/ 或用户原始 GLB；批次 7（含 7.1）已由监督独立复验通过并全部关闭。
- 修复：同版本双产物合约 `was-dual-artifact-export-v1` 原子绑定动态/静态 GLB、基础图集、Team Color 遮罩、manifest/events/音效与双 Godot 报告；动态 8×12=96 帧、静态 1 帧单方向；Godot 规则升 `godot-sprite-atlas-v2` 并逐帧禁染/可染、8 色共享图集逐像素校验；独立 GLB Godot `godot-animation-coverage-v3`；时间轴/音效只同步不重绘；遮罩 staging/复验/回滚；失败清理与单步骤重试复用；manifest SHA-256 服务端锚点覆盖缓存/时间轴/遮罩/别名物化，篡改 fail-closed；ExportView 双产物下载/SHA/失败恢复入口。
- 验证：真实 Mac `ROUND11_BATCH8_REAL_PROBE_OK`（静态 1 帧 32×32、动态 96 帧 768×512 双图集、96/96 禁染可染、Godot 双报告、证据副本 34 项校验、只读 SHA 未变）；真实 Chrome `ROUND11_BATCH8_EXPORT_UI_OK`（6 文件下载/SHA、失败恢复、1440×849/480px/浅色、0 browser error）与 `UI_SMOKE_OK`（18 屏/0 error）；定向 `test_round11_batch8.py` 2/2、`test_p3_render.py` 6/6、`test_round5_render.py` 17/17；vue-tsc 通过、Vite 108 modules / 1.13s；完整 run_tests.sh → Ran 310 tests in 936.454s — OK（0 skipped）。
- 边界：开发夹具仅行为回归，不是正式授权复杂美术；真实底账 9/7/2/0/9 缺样阻塞、delivery_ready=false；52 骨 Meshy diagnostic_only、12 动作 basic_placeholder、60Hz 握点漂移/脚滑限制保持；未实机 Linux/4.3.2/Godot 4.7.2、未调用收费 API/上传/TRELLIS.2、未做长时压测/正式美术人工验收/Tauri 原生逐按钮；等待监督独立复验。

> 以下批次 7.1 及更早章节为历史当轮自测；批次 7（含 7.1）监督后续已复验通过并全部关闭。

## 第十一轮收尾批次 7.1 状态（2027-01-02；监督后续已复验通过并关闭 R11-B7-01/B7-02/B7-03，批次 7 正式关闭）

- 基线与状态：保留批次 0～6.2 与批次 7.0 全部未提交改动；未 commit/push、未改 .supervision/ 或用户原始 GLB；监督独立复验确认 R11-B7-01、R11-B7-02 通过并关闭，R11-B7-03 因旧报告缺旋转字段显示实测 0 保持整改中 / 待监督独立复验。
- 修复：MountsView.vue 新增严格 finiteNumber/nonNegativeNumber/nonNegativeInteger 校验；seat 位置/转向跟随、位移/旋转行程全 seat 有限非负才显示实测，任一缺失/非法显示“未测量”；root_motion_channels/removed/duplicate_root_motion 与轮轴字段同样严格处理；data-evidence-state 与 data-evidence-unmeasured-warning 提供 DOM 证据，旧报告只读，保留“合成并验证”重新生成入口。
- 验证：真实 Chrome 旧+新报告回归 ROUND11_BATCH7_1_LEGACY_UI_OK（修复前 0.000°/0.00° → 修复后未测量/需重新合成；其它缺失字段同样未测量；重新合成恢复 1.73e-5°/45.00°）；ROUND11_BATCH7_MOUNTS_UI_OK、UI_SMOKE_OK（18 屏/0 error）、ROUND11_BATCH7_REAL_PROBE_OK 保持；vue-tsc 通过、Vite 108 modules / built in 1.60s；完整 run_tests.sh → Ran 308 tests in 965.357s — OK（0 skipped）；原始 SHA 未变。
- 边界：仅前端证据呈现修复，不改 Blender/Godot 组合实现/阈值；真实底账 9/7/2/0/9 缺样阻塞、delivery_ready=false；52 骨 Meshy diagnostic_only、12 动作 basic_placeholder；未实机 Linux/4.3.2/Godot 4.7.2、未调用收费 API/上传/TRELLIS.2、未做长时压测/正式美术人工验收/Tauri 原生逐按钮；等待监督独立复验。

> 以下批次 7.0 及更早章节为历史当轮自测记录；R11-B7-01/B7-02 后续已关闭，R11-B7-03 转入 7.1。

## 第十一轮收尾批次 7 状态（2027-01-02，批次 6 已关闭；R11-B7-01、R11-B7-02、R11-B7-03 仍为整改中 / 待监督独立复验；批次 7 未关闭，未进入批次 8）

- 基线与红线：在 was-final-audit-batch0 / HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976 保留批次 0～6.2 全部未提交改动；未 commit/push、未改 .supervision/、未改用户原始 GLB；正式环境 macOS Apple Silicon + Blender 5.3.1 + Godot 4.8。
- R11-B7-01：Linux 审计 3 条骑乘非环境错误在 Mac 单独复跑 3/3 OK（5.527s / 2.361s / 13.045s），归因 Linux 环境/夹具差异、Mac 未复现；未加 Linux/旧版兼容分支。
- R11-B7-02：修复真实组合终态再组合绕过（rider/profile/mount 前置 409 terminal_multi_armature，catalog 过滤，旧 profile 纵深拦截，jobs/versions/files 不变）；turn_sync=false→400；Blender/Godot 世界空间 hips/座位旋转跟随实测与 1° 门禁、Godot 按峰值行程选动作；临时派生 45° yaw + 根位移战车真实合成 seat 0.6374359m / 44.99998° / 转向跟随误差 1.73e-05°、wheel_L/R 359.99848°/359.99917°、无重复根位移/残留根通道 0；换人/移除仅影响对应组合；容量/第三人/单座超员/错动作名/坏姿态/坏轮轴门禁保持。
- R11-B7-03：MountsView 验收证据区（座位/姿态、位置/转向跟随误差、最大位移/转向、根运动、轮轴同步与阻断原因）；真实 Chrome ROUND11_BATCH7_MOUNTS_UI_OK（1440×849/480px/浅色/刷新持久化，0 browser error）、UI_SMOKE_OK（18 屏/0 error）、真实 Mac ROUND11_BATCH7_REAL_PROBE_OK；真实产物/日志/截图/SHA 见 evidence/round11_batch7/。
- 回归：新增 test_round11_batch7.py 3 项（305→308，删除 0），红→绿 3/3 OK 17.839s；p5 11/11 OK 55.103s、round5 8/8 OK 17.381s；完整 run_tests.sh → Ran 308 tests in 844.555s — OK（0 skipped），vue-tsc 通过、Vite 108 modules / 1.18s；首次全量失败与修正见证据。
- 边界：开发夹具仅行为回归，不是正式授权马/象/车；真实底账 9/7/2/0/9 缺样阻塞、delivery_ready=false；52 骨 Meshy diagnostic_only、12 动作 basic_placeholder；未实机 Linux/4.3.2/Godot 4.7.2、未调用收费 API/上传/TRELLIS.2、未做长时压测/正式美术人工验收/Tauri 原生逐按钮；等待监督独立复验，不进入批次 8。

> 以下批次 6/6.1/6.2 章节为历史当轮自测记录；监督后续已关闭批次 6。

## 第十一轮收尾批次 6.2 状态（2027-01-01，R11-B6-01、R11-B6-02 已由监督独立复验通过并关闭；**R11-B6-03 仍为整改中 / 待监督独立复验**；批次 6 未关闭，未进入批次 7）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～5.1 与批次 6/6.1 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督批次 6.1 复验：R11-B6-01、R11-B6-02 通过并关闭；R11-B6-03-R2 通过；R11-B6-03-R1 的 missing/stale/blocked/action_unsupported 已修复，仅剩 superseded 残留。
- **R11-B6-03-R1 残留修复**：`batch.retry_precondition()`：`preconditioned = job_type in PRECONDITION_JOB_OPERATIONS or job_type == "retarget_preview"`（缺失资产 asset_not_found）；顺序 资产存在 → busy(asset_version_busy) → latest/source_version_superseded → retarget_preview_precondition()；冻结 source_version≠latest → ok=false/source_version_superseded（recovery=/library），POST retry 409 + X-WAS-Precondition-Code、在 db.create_retry_job 前拦截（state/attempt 不变、无新 job/版本/指针/缓存）；当前版本保持 missing→retarget_mapping_missing、stale→retarget_mapping_stale、blocked→retarget_mapping_blocked、不支持动作→retarget_action_unsupported 与有效映射 200→passed（attempt+1、候选 v0002）；failed/interrupted/cancelled 一致；_job_public.retry_precondition 同步显示。
- **监督探针等价复跑**：retarget_retry_superseded_probe —— latest_after_new_version=v0002（imported）；ordinary_writer_control_retry_gate={ok:false, source_version_superseded}；shared_retry_precondition={ok:false, code:source_version_superseded}；retry_api_status=409；jobs 2→2；retried_job_final={state:failed, attempt:1, result_version:null}；latest_after_retry=v0002；versions 仅 [v0002, v0001]、无 v0003/pointer。retarget_retry_gate_probe(missing) 409/attempt 1→1、correction_application_probe 6/6 true、candidate_timeline_target_probe PUT 409/events=[] 保持。
- **回归与真实环境**：`test_round11_batch6.py` 6→7 项（新增 test_retry_gate_rejects_superseded_source_version_for_retarget_jobs）定向 **Ran 7 tests in 22.083s — OK**；test_round11_batch5.py 4/4 完整回归通过；完整 `run_tests.sh` → **Ran 305 tests in 881.757s — OK（0 skipped）**（既有 304 项全部保留 + 1 项新回归），`vue-tsc` 通过、Vite 108 modules / 1.40s；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`（候选 SHA-256 8f754f11… / 4,771,132 bytes、Godot scale 0.947368 / hips 0.907031 / height 1.799999、4 片段形变 passed、保留校验全真）；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`（0 browser error）；`UI_SMOKE_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变。
- **边界**：R11-B6-01、R11-B6-02 已关闭不重开；R11-B6-03-R2 通过保持；**R11-B6-03 仍为整改中 / 待监督独立复验**；批次 6 未关闭、未进入批次 7；52 骨 Meshy 仍 `diagnostic_only`、来源授权 missing、`delivery_ready=false`；12 动作仍基础/占位，was_retarget_* 继承占位质量（walk 无脚 IK、最低趾 −1.611mm、60Hz 握点漂移、脚滑无阈值）；34 根非核心骨未驱动/透传；整体镜像/左右反向/异常比例/缺关键骨/重复骨名只阻断不自动修复；root_yaw 校正代码路径已实现但 52 骨样本 root_yaw=0°，非零 root_yaw 未实机验证；未调用收费 API/上传/安装 TRELLIS.2/实机 Blender 4.3.2；未做长时压测、正式美术人工验收、Tauri 原生逐按钮验收；ad-hoc 分发/公证暂缓；证据 `evidence/round11_batch6_2/`。

## 第十一轮收尾批次 6.1 状态（2027-01-01，R11-B6-01 / R11-B6-02 / R11-B6-03 仍为**整改中 / 待监督独立复验**；批次 6 未关闭，未进入批次 7）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～5.1 与批次 6 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督批次 6 复验主链通过；三项阻断整改中。
- **校正实际落地（R11-B6-01-R1 / R11-B6-02-R1）**：候选 GLB 追加 `WAS_RetargetCorrection` 根节点（scale 0.947368、ground_offset→translation、root_yaw→rotation；原 nodes/meshes/skins/bufferViews/accessors/BIN 前缀保持，仅追加 1 个校正节点），was_retarget_* 追加 translation/scale 通道；`_mesh_y_bounds()` 世界空间化；`_motion_metrics()` 校正后骨架 FK；`applied_correction` + 校准门禁；Godot 实测 skeleton_global_scale 0.947368 / hips_global_rest_y 0.907031 / skinned_mesh_world_height 1.799999；Three.js 实测 modelWorldHeight 1.8 / rootWorldY 0.907031；候选 SHA-256 `8f754f11…` / 4,771,132 bytes；mapping_sha256 保持 e6c200f7…；Godot 4 片段形变全部 passed；保留校验全真。
- **retry 门禁（R11-B6-03-R1）**：retry_precondition 对 retarget_preview 调用 retarget_preview_precondition，missing/stale/blocked/action_unsupported 在重新排队前 409（不改 state/attempt、不建 job）；有效映射保留既有重试。
- **候选时间轴隔离（R11-B6-03-R2）**：AnimationView 候选期间事件区只读（按钮禁用 + 提示、timelineKey candidate 专属键、loadTimeline 不读写原版本、save/add/delete 提前返回）；`PUT /timeline` 对版本不拥有片段返回 409 `timeline_action_not_found`；退出候选恢复原 Walking 编辑保存（revision 1），原 v0001 was_retarget_walk 保持 events=[]/revision 0。
- **回归与真实环境**：监督原探针等价复跑 correction_application_probe 6/6 true、retarget_retry_gate_probe shared_retry=retarget_mapping_missing / retry_api 409 / attempt 1→1、candidate_timeline_target_probe PUT 409 / events=[]；`test_round11_batch6.py` 6/6 OK（21.189s）、`test_round11_batch5.py` 4/4 OK；完整 `run_tests.sh` → **Ran 304 tests in 867.042s — OK（0 skipped）**（既有 302 项全部保留 + 2 项新回归），`vue-tsc` 通过、Vite 108 modules / 1.48s；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`；回归 `UI_SMOKE_OK`、`ROUND11_BATCH5_ANIMATION_UI_OK`、`ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变。
- **边界**：R11-B6-01/02/03 仍为**整改中 / 待监督独立复验**，批次 6 未关闭、未进入批次 7；52 骨 Meshy 仍 `diagnostic_only`、来源授权 missing、`delivery_ready=false`；12 动作仍基础/占位，重定向片段继承占位质量（walk 无脚 IK、最低趾 −1.611mm、60Hz 握点漂移、脚滑无阈值）；34 根非核心骨未驱动/透传；整体镜像/左右反向/异常比例/缺关键骨/重复骨名只阻断不自动修复；root_yaw 校正代码路径已实现但 52 骨样本 root_yaw=0°，非零 root_yaw 未实机验证；未调用收费 API/上传/安装 TRELLIS.2/实机 Blender 4.3.2；未做长时压测、正式美术人工验收、Tauri 原生逐按钮验收；ad-hoc 分发/公证暂缓；证据 `evidence/round11_batch6_1/`。

## 第十一轮收尾批次 6 状态（2027-01-01，R11-B6-01 / R11-B6-02 / R11-B6-03 均为**整改中 / 待监督独立复验**；批次 5（含 5.1）、批次 4 已由监督独立复验正式关闭；批次 6 未关闭，未进入批次 7）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～5.1 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。批次 5（含 5.1）与批次 4 已由监督独立复验通过并关闭；真实底账 9 路径/7 唯一 SHA/2 对重复/0 eligible/9 验收类缺样阻塞/`delivery_ready=false` 保持；52 骨 Meshy 仍 `diagnostic_only`、来源/授权 missing。
- **R11-B6-01**：`skeleton_retarget.py` 静姿语义映射：18 核心角色按“名称线索→静姿核验”（静姿世界位置/正交基/父子链/左右 +X/比例）；重复 `ambiguous`、缺失 `missing`、父角色未映射/祖先链不一致 `parent_unmapped`/`hierarchy_mismatch`、根嵌套 `merged_root`、左右反向 `side_mismatch`、异常比例 `proportion_anomaly`；非核心 34 骨 `passthrough_undriven`（finger 30/toe 2/Spine1-2）；校正轴矩阵 A=R_s^T·R_t、身高缩放 0.947368（1.9→1.8m）、髋高残差 0.019631m、接地残差 0.0m、根朝向 0°、`world_delta_conjugation`。
- **R11-B6-02**：追加式 GLB 重定向烘焙 `was_retarget_idle`/`was_retarget_walk`（原 Running/Walking、贴图、网格、节点、skin、bufferView/accessor、BIN 前缀逐项校验不变）；候选预览版本 v0002 `state=candidate`（`preview_candidate_not_published`，latest 仍 v0001、无 pointer）；Godot 4.8 rule v3 全片段形变 Running 1.4152m/1920、Walking 0.7753m/1920、was_retarget_idle 0.0373m/974、was_retarget_walk 0.6460m/1753；FK idle 0.0191m/2.5°、walk 0.3691m/25.0°/左右反相/最低趾 −1.7mm；真实 Chrome `was_retarget_walk` 真实播放（时间推进/循环、非根旋转 3.32°）、退出候选原 Walking 可播放；缺前臂负例标准动作禁用、原片段保留播放（0→1.0333）、job 409 无 job/版本/pointer。
- **R11-B6-03**：`db.py` schema 15 `retarget_mappings`；`PUT /retarget/mapping` revision CAS（缺 revision 409、陈旧 revision 409；首写 revision 0/缺省→1）；绑定 asset_version/SHA/bytes/源骨集合哈希/模板/规则/校正版本；内容/版本/骨集合变化 → `stale` → job 409 `retarget_mapping_stale`、`jobs_delta=0`；重新保存 revision 2 恢复 current；`batch.retarget_preview_precondition()` 共用门禁；AnimationView 左侧“异构骨架适配”面板（18/18、状态、34 透传分类、校正/接地摘要、逐角色中文阻断原因、保存映射/预览/退出候选入口）。
- **回归与真实环境**：`test_round11_batch6.py` 4 项 13.086s OK；真实 Mac `ROUND11_BATCH6_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH6_RETARGET_UI_OK`；完整 `run_tests.sh` → **Ran 302 tests in 855.316s — OK（0 skipped）**，`vue-tsc` 通过、Vite 108 modules / 1.62s；回归 `UI_SMOKE_OK`、`ROUND11_BATCH5_ANIMATION_UI_OK`、`ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 52 骨 GLB/用户 GLB/夹具/底账 SHA 未变。
- **边界**：R11-B6-01/R11-B6-02/R11-B6-03 仍为**整改中 / 待监督独立复验**，批次 6 未关闭、未进入批次 7；52 骨 Meshy 仍 `diagnostic_only`、不计入验收覆盖、`delivery_ready=false`；12 动作仍基础/占位，重定向片段继承占位质量（无脚 IK/60Hz 握点漂移/脚滑无阈值）；34 根非核心骨未驱动/透传；整体镜像/左右反向/异常比例/缺关键骨/重复骨名只阻断不自动修复；未调用收费 API/上传/安装 TRELLIS.2/实机 Blender 4.3.2；未做长时压测、正式美术人工验收、Tauri 原生逐按钮验收；ad-hoc 分发/公证暂缓；证据 `evidence/round11_batch6/`。

## 历史第十一轮收尾批次 5.1 状态（监督复验通过并关闭，批次 5 正式关闭；2027-01-01）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～5 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督批次 5 复验：R11-B5-03 通过并关闭；R11-B5-01-R1（时间轴事件缓存不一致）与 R11-B5-02-R1（Godot 强制检查未升级规则版本）阻断，批次 5 不关闭。
- **R11-B5-01-R1**：`db.list_timeline_revisions()`；`pipeline` 新增 `_canonical_timeline_event` / `_timeline_event_snapshot`（逐动作 time_seconds/event_type/label/sound_id/target/metadata 规范排序 + revision）、`_source_action_names`、`_predicted_preserved_action_ids`；`make_cache_key` equip/actions 纳入 `timeline_events`（equip 全部已存事件；actions 仅最终 preserved_ids）；`_preserve_timeline_events()` 幂等（仅目标 revision==0 且无存储行才复制，冲突保留目标状态）；非 preview cache-hit 也补拷，actions cache-hit 幂等补写 `asset_actions`。E1→E2 后相同请求发布新版本并携带 E2（equip v0002→v0003、actions v0003→v0004）；源不变仍 cache_hit；删除/重建失效；目标独立编辑不被覆盖；preview 候选无事件且 confirm 409，正式重跑补拷。
- **R11-B5-02-R1**：`GODOT_ANIMATION_VERIFY_RULE_VERSION` 与 GDScript `RULE_VERSION` 同步升为 `godot-animation-coverage-v3`（`_godot_step` 强制匹配；`_manifest_matches_version` 旧 v2 缓存不复用）；`history_inventory._animation_evidence_gaps()` 只读检查 actions 的 action_details/action_event_validation/clip_metadata/import_fps（有装备时 equipment_grip_checks）与 equip 的 action_events/action_details；旧 v2 与伪改标 v3 缺证据 → `recheck_required=true`，历史 manifest 只读不重写。
- **回归与真实环境**：新增 3 项回归；修复前 red（batch5 新回归 `Ran 2 tests in 19.771s — FAILED (failures=2)`、旧 v2 inventory `recheck_required=False`）→ 修复后定向 6/6 OK（85.346s）、R8 15/15 OK（162.366s）、R2/R3 22/22 OK（18.236s）；完整 `run_tests.sh` → **Ran 298 tests in 807.880s — OK（0 skipped）**，`vue-tsc` 通过、Vite **108 modules / 1.09s**；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`、`ROUND11_BATCH2_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`、`UI_SMOKE_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；监督原探针副本复跑转绿；原始 GLB/夹具/底账 SHA 未变；测试辅助 `round11_batch5_animation_ui.py` 等待服务端前置条件加载后再点击模板（不降低断言）。
- **边界**：R11-B5-01、R11-B5-02 仍为**整改中 / 待监督独立复验**，批次 5 不关闭、暂不进入批次 6；独立剑/盾/剑鞘/独立体型/宽衣农民缺样阻塞；12 动作基础/占位、脚滑无硬阈值、60Hz 插值握点漂移为占位局限；未调用收费 API/上传/安装 TRELLIS.2/实机 Blender 4.3.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；ad-hoc 对外分发/公证暂缓；证据见 `evidence/round11_batch5_1/`。

## 第十一轮收尾批次 5 状态（2027-01-01，R11-B5-01、R11-B5-02、R11-B5-03 仍为**整改中 / 待监督独立复验**；批次 4 已由监督独立复验正式关闭；批次 5 暂不关闭，暂不进入批次 6）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留批次 0～4.2 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督复验：4.2 通过（旧 4.0 未确认草稿 409/jobs 0→0、旧已确认 v2 重算发布 v0002、blocked 确认保持 false、4.1 原探针保持），R11-B4-01/02/03 全部关闭，批次 4 正式关闭并放行批次 5；批次 5 尚未验证。
- **R11-B5-01 动作库闭环**：`resources/templates.json` 12 个标准人形动作全部 `data_grade=basic_placeholder` + `quality`（握点/脚滑/循环/事件/装备/局限）与 `action_quality_policy`（脚滑硬阈值 null，不自造门禁）；`templates.py` 校验。`pipeline.py` manifest 完整记录 `action_details`（fps/export_fps/loop/track_bones/requires_equipment_slots/data_grade/quality/events）、`action_validation`、`timebase_rescale`、`action_event_validation`、`action_library_capabilities`、`action_quality_policy`；保留 `manual_wave`/`elbow_test` 等既有/手工片段及元数据；新增 `_preserve_timeline_events()` 把源版本手写 timeline 事件复制到 equip/actions 新版本（记录 `preserved_from_version`/`preserved_from_event_id`），equip manifest 携带源 `action_events`；`ACTION_ALGORITHM=apply-actions-v3`、`EQUIPMENT_ALGORITHM=apply-equipment-v3-preserve` 使旧缓存失效。`AnimationView.vue` 增加基础/占位说明、质量卡、空选择直接原因与可见问题恢复按钮。真实 Chrome 多选 5（idle/walk/attack/block/draw_weapon）→单独试播 elbow_test 且选中保持 5→应用 v0004→关闭重开 7 片段齐全；`manual_wave`/`elbow_test` 手写事件保留；重复请求 cache_hit 无 v0005。真实 Mac baseline 12 动作全部通过 Blender 5.3.1 + Godot 4.8，动作名/时长/fps/循环/轨道骨名/事件（attack_peak@0.42s、socket_switch@0.5s/第 6 帧）与 manifest/Godot 一致；空选择/缺装备/缺骨/模板不匹配在 job 前 409 且恢复入口正确。
- **R11-B5-02 握持/收剑**：`apply_actions.py: bake_socket_switches()` 逐帧 13/13 校验实际/期望 helper 变形，实测最大矩阵误差 **1.79e-7**（门禁 ≤1e-4）、`switch_continuity_ok=true`；`godot_verify.py` 支持 `import_fps=12` 写 `.import` `animation/fps`、`expected_action_meta`/`expected_equipment`，返回 `clip_metadata`（实际轨道骨名/关键帧数/时长/按 manifest 应用的 loop mode/事件时长合法）与 `equipment_grip_checks`（真实蒙皮相对 socket 骨握点、收剑切换前手骨漂移、60Hz 步长/连续性、结束后 hand.R 脱离）；`_godot_step` fail-closed 校验。真实 Mac 探针 baseline 12 动作 + 0.72 均匀缩放副本（仅尺度验证，不冒充独立体型）右手青铜短剑/左手太阳圆盾/sheath.R 罗马短剑：帧对齐最大握点漂移 ≤**1.81e-6 m**；draw_weapon 切换前手骨漂移 **4.93e-7 m**、结束后 hand.R 局部脱离 **1.7467 m**；候选预览 `state=candidate` 不发布/不改 latest/无 pointer 变化，正式发布 v0005。**占位局限**：60Hz 插值握点漂移 ranged_attack≈0.308m、build≈0.169m、attack≈0.075m、run≈0.052m、gather≈0.048m、death≈0.032m、elbow_test≈0.013m、walk≈0.003m 等已记录在质量表，不宣称正式美术握持通过；独立剑鞘/独立体型缺样未验证。
- **R11-B5-03 原地预览与双手约束**：`GlbViewer.vue` `inPlace` 仅 Three.js 内存预览：识别根骨（标准人形 hips），开时只将根 `.position` 水平 X/Z 归零到起始值、保留竖向/根旋转/非根旋转/蒙皮形变；不改源 GLB/已发布版本，关闭恢复；不可安全处理 `supported=false` 禁用解释；`clip-motion` 给 `AnimationView.vue`，无根水平位移片段禁用并显示“当前片段没有根骨骼水平位移，无需原地预览”，可用时显示“仅预览，不改文件”。真实 Chrome 受控根位移夹具（hips 0→1m→0）：关闭 t≈0.5833s 根水平位移 **1.000000m**/非根旋转 **60.1852°** → 开启有效/真实根水平位移 **0.000000m**、非根旋转仍 **60.1852°** → 关闭恢复 **1.000000m**；切换不改源 SHA/job/版本/latest。双手约束明确不支持：`action_capabilities.two_handed_constraint.supported=false` + 原因/恢复建议；UI 禁用 ToggleSwitch 并显示直接原因；`batch.two_handed_constraint_requested()` 统一在参数校验/批量 `_resolve_actions`/`_effective_config` 与 `pipeline._execute_action_pipeline` 拒绝 true，API 409 `two_handed_constraint_unsupported`、恢复 `/model/equipment`/`open_equipment`，batch precheck 同码 blocked，不创建 job/版本/指针。
- **回归与真实环境**：红测（冻结 4.2 快照 APFS 临时副本 + 新测试）`Ran 2 tests in 6.257s — FAILED (failures=2)`（缺 `data_grade`；equip 后手写事件变 `manifest_default` 而非 `stored`）→ 当前新回归 2/2 + P6 draw_weapon 1/1 **3/3 OK（36.115s）**；完整 `run_tests.sh`（Mac 默认 TMPDIR，Blender 5.3.1 + Godot 4.8）→ **Ran 295 tests in 751.118s — OK（0 skipped）**（既有 293 项全部保留 + 2 项新回归）；`vue-tsc` 通过、Vite **108 modules / 1.19s**；真实 Mac `ROUND11_BATCH5_REAL_PROBE_OK`（baseline 12 动作+0.72 仅尺度副本、候选不发布、v0005 正式发布）与 `ROUND11_BATCH2_REAL_PROBE_OK`；真实 Chrome `ROUND11_BATCH5_ANIMATION_UI_OK`、`UI_SMOKE_OK`（18 屏/cards=6/0 error）、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`ROUND11_BATCH4_CALIBRATION_UI_OK`；原始 GLB/夹具/底账 SHA 未变。
- **边界**：R11-B5-01/R11-B5-02/R11-B5-03 仍为**整改中 / 待监督独立复验**，批次 5 不关闭、暂不进入批次 6；真实独立剑/盾/剑鞘/独立体型/宽衣农民缺样阻塞保持；0.72 副本仅尺度验证；脚滑无批准硬阈值仅定性记录；60Hz 插值握点漂移作为待打磨风险；未调用收费 API/上传/安装 TRELLIS.2/实机 Blender 4.3.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；ad-hoc 对外分发/公证暂缓；真实底账 9/7/2/0、9 验收类缺样阻塞、`delivery_ready=false` 保持。

## 历史第十一轮收尾批次 4.2 状态（监督复验通过并关闭，批次 4 已正式关闭；2027-01-01）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留此前全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督复验：4.1 对当前新创建草稿的无草稿/未确认/批量/默认 UI/revision 整改通过，但冻结 4.0 快照落库的高把握未确认草稿（`user_confirmed=0 / assessment.user_confirmed=false / assessment.status=ready / assessment.can_bind=true / rule_version=rig-prebind-gate-v1`）被 4.1 公共前置判为 `ok=true/ready` 并 POST 200 创建 job（R11-B4-02-R3 阻断）。
- **修复（`backend/warfire_asset_studio/rig_calibration.py`）**：`PREBIND_RULE_VERSION` 升为 `rig-prebind-gate-v2` 并登记已知旧版本 `rig-prebind-gate-v1`；新增 `_recompute_draft_assessment()` / `_draft_provenance_issues()` / `_authoritative_draft_assessment()`，基于服务端 markers/auto_markers/probe/options/views_reviewed/user_confirmed 按当前规则重算并应用 `preview_options_stale`；`validate_draft_for_binding()` 不再信任持久化 `assessment.can_bind`，成功前要求顶层与评估确认均为真、`can_bind=true` 且无 provenance 缺陷；旧未确认字段自洽草稿重算 `can_bind=false` → 409 `prebind_confirmation_required` + `/model/rigging` + `confirm_prebind_calibration`；字段矛盾/缺失/未知规则版本 → 409 `prebind_provenance_conflict`；`draft_public()` 返回重算 assessment、`provenance_conflict`、`stored_assessment_rule_version`；`update_draft()` 不再写“已确认但 blocked”的矛盾记录；cancelled/superseded 终态保持原公开评估。旧已确认草稿按 v2 重验通过可继续绑定，DB 原 v1 证据不被改写；规则版本进入 rig cache payload 使旧 v1 缓存键失效。
- **回归与真实证据**：`test_round11_batch4.py` 11→**15 项**（旧 4.0 未确认两变体全部前置 409、`jobs_delta=0`、无 Blender/版本/指针/旧记录改写，随后 PUT 显式确认恢复 v2；6 类矛盾/缺失 provenance 全部 409；旧 4.0 已确认草稿 v2 重验并真实 Blender 5.3.1 + Godot 4.8 发布 v0002、manifest v2、v1/v2 cache key 不同、v2 重跑 cache_hit；旧草稿 failed rig job retry 409 无新 job/Blender）。红测（4.1 快照副本 + 新测试）`Ran 4 tests in 2.219s — FAILED (failures=1, errors=3)` → 定向 **15/15 OK（43.981s）**；完整 `run_tests.sh` → **Ran 293 tests in 729.428s — OK（0 skipped）**，Vue typecheck 通过、Vite **108 modules / 1.15s**；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`（manifest `rule_version=rig-prebind-gate-v2`、确认后真实 v0001→v0002、1440×849/480×849/浅色、0 error）、`UI_SMOKE_OK`（18 屏/0 error）、`ROUND11_BATCH3_GOVERNANCE_UI_OK`、`ROUND11_BATCH2_PRECONDITION_UI_OK`；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`；原始 GLB/夹具/底账 SHA 未变。证据 `docs/warfire_asset_studio/evidence/round11_batch4_2/`。
- **边界**：R11-B4-02、R11-B4-03 仍为**整改中 / 待监督独立复验**，批次 4 暂不关闭、暂不进入批次 5；未调用收费 API/上传资产/安装 TRELLIS.2；未实机 Blender 4.3.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；ad-hoc 对外分发/公证暂缓；真实底账 9/7/2/0、9 验收类缺样阻塞、`delivery_ready=false` 保持。

## 历史第十一轮收尾批次 4.1 状态（2027-01-01，R11-B4-02、R11-B4-03 仍为**整改中 / 待监督独立复验**；R11-B4-01 已由监督独立复验通过并关闭；批次 4 暂不关闭，暂不进入批次 5）

- **基线与状态**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 保留此前全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。监督独立复验结论：R11-B4-01 通过并关闭；R11-B4-02、R11-B4-03 仍整改中/待监督独立复验，批次 4 暂不关闭、暂不进入批次 5。
- **R11-B4-02-R1 统一无骨架 rig 门禁**：`rig_calibration.binding_draft_gate()` 统一校验：已有蒙皮走既有复用/重绑；无骨架模型必须引用与资产/版本/实际 GLB SHA/bytes/模板/revision/评估/确认匹配的服务端草稿。无草稿 409 `prebind_calibration_draft_required`（中文原因 + `/model/rigging` `open_prebind_calibration`）；未确认 409 `prebind_confirmation_required`；取消/版本/SHA/模板失配均拒绝。`batch.operation_precondition` 使用同一门禁；`batch.precheck_row()` 对无骨架 rig-create 直接 `blocked/prebind_calibration_draft_required`，不生成 `auto_bind`；batch execute 409 `no_ready_rows` 且 `jobs_delta=0`；`pipeline` 在 cache lookup 前再次校验，`_execute_batch_item()` 对 `has_rig=false` 纵深拒绝，绝不调用嵌套 rig。批次暂不支持带草稿行，操作员须先在单件页确认绑定，再对已蒙皮版本做批量装配/动作。
- **R11-B4-02-R1 禁止伪造确认**：未批准任何高把握自动接受路径。未确认草稿 `status=ready/needs_confirmation` 时 `can_bind=false`、`manual_confirmation_required=true`、`user_confirmed=false`、`auto_accepted=false`；`resolve_draft_for_pipeline()` 不改写 false，直接抛 `prebind_confirmation_required`；`bind_template.py` 仅 `can_bind=true` 可正式绑定，内部非发布 `binding_diagnosis` 用 `diagnostic_mode` 且报告保持未确认/未自动接受。结果与 manifest 记录真实 `user_confirmed`、`auto_accepted=false`、`views_reviewed`、`assessment.status`。RiggingView 默认“保存绑定”先打开可审阅遮罩并显示“待人工确认/中文提示”，必须核对、勾选并点击“确认标记并绑定”；未确认前无 job/版本/指针。`prebindEntryAllowed` 确保新前置码不会被 UI 误禁用，唯一恢复入口可进入校准。
- **R11-B4-02-R2 revision**：公共 PUT 缺 `revision` 返回 409 `rig_calibration_revision_required`；过期/并发使用 409 `rig_calibration_revision_conflict`；DB `UPDATE ... WHERE id=? AND revision=?` 原子条件 + rowcount 校验/回滚，`StaleRevisionError` 转 409；缺省、过期与双线程同旧 revision 并发均不改草稿/仅一个胜者。
- **R11-B4-03-R1 回归**：`test_round11_batch4.py` 扩充到 **11 项**，新增无草稿单件/批量低高把握阻断、未确认 provenance、revision 缺省/过期/并发；按新批准政策同步既有测试夹具（P1/P2/R5/R9/R10 的正式 rig 前置改为显式确认草稿；直接适配器 anatom fit 测试显式传 internal confirmed，不降低阈值；P2 全链/失败恢复先单件确认绑定再批量复用/装配）。既有 286 项方法全部保留、无 skip/xfail。
- **验证**：定向 11 项 **OK（41.162s）**；完整 `run_tests.sh` → **Ran 289 tests in 923.759s — OK（0 skipped）**，`vue-tsc` 通过、Vite **108 modules / 1.47s**；监督原探针当前工作树复跑符合：`auto_bind_probe` 409/v0001/no jobs、`batch_auto_probe` blocked/409/no jobs、`prebind_gate_probe` 409/jobs_delta=0、`draft_provenance_probe` 409/v0001/user_confirmed=false、`revision_probe` missing rejected；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`（默认“保存绑定”打开“待人工确认”遮罩、未确认无 v0002、确认后真实 v0001→v0002）、既有 `ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK`；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`；原始 GLB/资源底账 SHA 未变。证据 `docs/warfire_asset_studio/evidence/round11_batch4_1/`。
- **边界**：R11-B4-02、R11-B4-03 仍为**整改中 / 待监督独立复验**，不自行关闭；R11-B4-01 已由监督关闭并保留统计口径提醒（96 观测=8 样本行×12 关节含同源成对，不是 96 独立人体；按 same_source_group 去重 P95 不同，试行线仍非门禁）；真实底账 9/7/2/0、9 验收类缺样阻塞、`delivery_ready=false` 保持；未调用收费 API/上传资产/TRELLIS.2/实机 Blender 4.3.2，正式复杂美术人工验收/长时压测/Tauri 原生逐按钮未做，ad-hoc 对外分发/公证暂缓。

> 监督复验更新（2027-01-01）：R11-B4-01 已通过并关闭；R11-B4-02/03 转入批次 4.1，以下为历史批次 4 记录。

## 第十一轮收尾批次 4 状态（2027-01-01，R11-B4-01 / R11-B4-02 / R11-B4-03 均为**整改中 / 待监督独立复验**）

- **基线与保留**：在 `was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976` 上保留此前全部未提交改动；未 reset/amend/commit/push，未改 `.supervision/`、未改用户原始 GLB；原 278 项测试全部保留，新增 8 项后端回归后完整 `run_tests.sh` 为 **Ran 286 tests in 698.486s — OK（0 skipped）**；前端 `vue-tsc` 通过、Vite **108 modules / 1.16s**。
- **R11-B4-01 可复跑基准**：新增 `rig_calibration.py`、`rig_calibration_baseline.py`、`blender_scripts/rig_calibration_preview.py`、`resources/rig_calibration_annotations.json`。基准读取真实夹具与只读副本，输出 `rig_calibration_baseline.json`、`rig_calibration_joint_errors.csv`、18 张正侧 SVG（含 64×64 三角栅格投影真实轮廓、预测点与参考点）。9 样本中真实独立几何/服装 3 套、参数化测试夹具 2 套、几何缩放 `mannequin_scale_0.82` 1 套（明确不冒充独立体型且不计入分位数）；96 个核心关节观测总体 median **2.256171% 身高（0.040905 m）**、P95 **5.362349% 身高（0.106556 m）**、worst **8.312811% 身高（0.128871 m，`short_broad_apose/hip.L`）**。同源 mannequin static/rig 最大差异 0 m；soldier texture/white 最大 `hip.R` 2.7397% 身高；剑盾 texture/white 最大 `elbow.L` 1.6447% 身高并记录算法模式切换。试行参考线（median≤1%、P95≤2%）明确 **`approved=false/is_gate=false/status=provisional_reference_not_a_gate`**，`hard_gate_applied=false`；实测超线仍为 `status=measured`，未被改写成硬门禁。
- **R11-B4-02 绑前标记与低把握门禁**：`db.py` schema 14 新增 `rig_calibration_drafts`；`rig_calibration.py` 统一 `normalize_markers`、`assess_prebind_calibration`、草稿创建/更新/取消/绑定前校验；`api.py` 提供 `POST/GET/PUT/DELETE /api/assets/{asset_id}/rig-calibration*`。评估覆盖缺失/非法坐标、`left_right_conflict`、`left_right_overlap`、`overlapping_joints`、`marker_out_of_bounds`、异常比例/长度/对称/镜像、`low_fit_confidence`、`ambiguous_geometry`、`missing_required_views`、`complex_mesh_source`、`preview_options_stale` 等，返回中文原因与单一恢复入口。`pipeline.py`/`batch.py` 只信任服务端草稿；裸 `calibration_markers`/`pre_bind_confirmed`/`views_reviewed`/`calibration_revision` 无草稿时 job 前 409 `prebind_calibration_draft_required`；草稿资产/版本/源 SHA/bytes/模板/revision/状态/确认失配均阻断；草稿 revision、标记、确认与 `rig_prebind_rule_version` 纳入 rig cache key，失败无版本/指针/成功缓存。`bind_template.py` 只应用经校验的标记，实际重写肩/肘/腕/指与髋/膝/踝/脚尖并重新执行解剖贴合门禁；只有显式人工确认才可覆盖自动置信度/中心线复核错误，终末越界、骨段内部比例、对称等错误不被覆盖。
- **前端真实交互**：`RiggingView.vue` 新增全屏可滚动校准对话框：正/背标注视图（真实轮廓左右镜像并即时持久化）、正侧双视图叠加真实轮廓+自动/当前 16 关节标记、模板/接地/统一尺寸/目标身高、48 个坐标输入、步长、交换左右、重置、撤销/重做、核对正/侧视图、显式确认、取消返回预览、中文原因；确认前绑定按钮禁用；任何修改清除旧确认；`update_draft` 对标记/选项/视图变更重置确认，几何选项未重新预览则阻断。
- **R11-B4-03 真实验证**：定向 `test_round11_batch4.py` **8/8 OK（22.129s）**（含真实 Blender 5.3.1 预览/绑定与 Godot 4.8）；真实 Chrome `ROUND11_BATCH4_CALIBRATION_UI_OK`（0 browser error；1440×849 卡 1080×809、480×849 卡 464×833、内部滚动且底部按钮可达、浅色卡/SVG 随访、真实 `v0001→v0002`，人工标记写入 rest record）；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`；既有 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK`。原始只读 SHA 前后一致；证据目录 `docs/warfire_asset_studio/evidence/round11_batch4/`。
- **状态与边界**：R11-B4-01 / R11-B4-02 / R11-B4-03 均为**整改中 / 待监督独立复验**；批次 3 已由监督独立复验正式关闭（R11-B3-02 关闭，批次 3.1 三项保持关闭）；缺样类别保持**缺样阻塞**，真实底账仍 9 路径/7 唯一 SHA/2 对重复/0 eligible/9 验收类 blocked/`delivery_ready=false`；方案 A 继续显式拒绝多组 `JOINTS_n/WEIGHTS_n`。未调用收费 API/上传/安装 TRELLIS.2；未实机 Blender 4.3.2；未做正式复杂美术人工验收、长时大批量压测、Tauri 原生窗口逐按钮人工体验；ad-hoc 包对外分发/公证暂缓。

> 监督更新（2027-01-01）：`R11-B3-02` 已通过独立复验并关闭，批次 3.1 三项保持关闭，真实测试资产治理批次 3 正式关闭；以下为历史当轮记录。

## 第十一轮收尾批次 3.2 状态（2027-01-01，R11-B3-02 整改中 / 待监督独立复验，批次 3 不关闭）

- **服务端真实绑定诊断**：`AssetGovernanceRegistrationBody` 移除客户端 `diagnostic` 字段；`register_asset()` 不再接收/存储客户端诊断，registration 评估不再复用历史 `diagnostic_json`。DB schema 13 新增 `asset_binding_diagnoses`（id/asset/version/content SHA/bytes/job_id/report_path/report_sha256/rule_version/blender_version/created_at/evidence）。`pipeline.py` 新增受信 `binding_diagnosis` job；`binding_diagnose.py` 在临时 GLB 副本上用真实 Blender 5.3.1 导入并校验 armature/蒙皮/0 未绑定顶点/权重，临时旋转权重大骨测量真实顶点位移；未蒙皮人形先在临时副本调用既有 `bind_template.py` 真实绑定再验证，非人形未蒙皮明确失败；全过程不改原件、不写版本/发布指针。
- **API/校验**：新增 `POST /api/assets/{id}/governance/diagnose`（创建或复用同版本运行中 job；已有有效服务端记录自动复用，`force` 重跑）、`GET /api/assets/{id}/governance/diagnoses`（查询记录与当前版本有效性）；`GET /governance` 返回当前 `binding_diagnosis` 状态。`_binding_diagnostic_valid()` 校验 DB 记录 status/asset/version/content SHA/bytes/created_at、允许矩阵内 Blender 5.3.1、关联 job 类型/state/asset/version/期望 SHA/bytes/result diagnosis_id/report_sha256、workspace 内报告文件存在与 SHA/内容（工具/规则/资产/版本/job/内容字节/验证对象路径与 SHA/未绑定顶点=0/真实形变）；fresh_bind 额外校验 `bind_template_report` 文件与 SHA、输入不变、输出 SHA、rest record。任一缺失/不符保持 `sample_diagnostic_missing`（内容变化 `sample_sha_mismatch`）。
- **UI 对齐**：InspectView 对 `binding_required` 类别显示“真实绑定诊断（Blender 5.3.1）”块、状态徽标、记录摘要/错误与“运行/重新运行真实绑定诊断”按钮；轮询 `binding_diagnosis` job 并在完成后刷新诊断/治理；未获得 `status=passed` 服务端记录前禁用“保存验收登记”，失败/缺失明确 blocked，不显示假的“验收样本通过”；任务类型标签新增“真实绑定诊断”。
- **红→绿与真实正例**：新增 4 项回归在批次 3.1 旧快照上 `Ran 4 tests in 1.562s — FAILED (failures=2, errors=2)`（伪造 diagnostic 仍 `coverage_ready`、诊断端点 404/缺字段）；当前实现 `Ran 4 tests in 14.283s — OK`；治理文件 23 项 `Ran 23 tests in 21.770s — OK`。监督 `binding_provenance_probe` 旧快照伪造 → HTTP 200/`coverage_ready`，当前 → HTTP 200/`sample_diagnostic_missing`/`coverage_eligible=false`。真实绑定诊断探针 `ROUND11_BATCH3_2_REAL_BINDING_DIAGNOSIS_OK`：`mannequin_rig.glb` 既有蒙皮验证与 `mannequin_static.glb` 临时真实绑定均签发 `binddiag_*`、报告 SHA `243cb65c…`/`eb519251…` 可核验、源 GLB SHA 不变、无版本/指针；11 类诊断失配（报告缺失/越界/SHA 不符、job 非 passed/asset/version/result 不符、rule 不符、Blender 4.3.2、仅 structural_only、GLB 变化）全部 blocked。
- **完整验证**：完整 `run_tests.sh` → **Ran 278 tests in 704.880s — OK（0 skipped）**，Vue typecheck/Vite **108 modules / 1.54s**；监督 `version_action_probe`/`refresh_probe`/`logic_probe`/`delivery_purpose_probe`/`ui_gap_probe` 复跑通过；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`、Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK`（含真实绑定成功与失败路径）、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`UI_SMOKE_OK`（18 屏/0 error）通过；底账仍 9 路径/7 唯一 SHA/2 重复组/0 eligible/9 验收类 blocked/3 诊断保留/`delivery_ready=false`；用户原始 GLB SHA 与资源底账 SHA 未变。
- **状态/边界**：批次 3.1 的 R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2 已由监督复验通过；**R11-B3-02 真实绑定诊断证据链仍为整改中/待监督独立复验，批次 3 不关闭**；缺样类别均**缺样阻塞**，现有 9 份文件来源/授权 `missing`；方案 A 继续显式拒绝多组 `JOINTS_n/WEIGHTS_n`；未调用收费 API/安装 TRELLIS.2、未实机 Blender 4.3.2；证据 `docs/warfire_asset_studio/evidence/round11_batch3_2/`。

> 监督批次 3.1 复验结论：R11-B3-01-R1、R11-B3-03-R1、R11-B3-03-R2 已通过；R11-B3-02 用途/策略主体通过，真实绑定诊断证据链转入批次 3.2。

## 第十一轮收尾批次 3.1 状态（2027-01-01，整改中 / 待监督独立复验）

- **R11-B3-03-R1 版本/SHA 绑定**：`asset_governance.py` 新增 `_registration_binding_code()` 统一绑定 `asset_version` 与实际 GLB SHA/bytes；版本不一致返回 `sample_version_mismatch`，文件缺失返回 `sample_missing`，SHA/字节不一致返回 `sample_sha_mismatch`；失配记录将类别置未确认、使旧诊断失效且 `diagnostic_eligible=false`。覆盖登记与 `diagnostic_only` 登记均不得跨版本复用旧诊断；`diagnostic_only` 失配保持 `gate_applies=false/status=diagnostic_only`，不阻断普通编辑但不计覆盖/诊断资格，需重登记当前版本。`gate_asset`/`asset_status`/`precheck_row`/`operation_precondition`/`plan_jobs`/batch execute 使用同一判定。
- **R11-B3-01-R1 刷新重新授权**：`refresh_ledger_file()` 在内容 SHA/字节变化时追加 `audit_history`（旧 SHA/bytes/source/authorization），重置 `category_status=unconfirmed`、source/authorization=`missing`、删除旧诊断并重算新诊断；写盘后再次 evaluate 并返回最终报告（含 `ledger_sha256`）。内容未变文件继续复用既有确认与诊断；显式重新确认后才可恢复 eligible。
- **R11-B3-02-R1 用途与诊断策略**：拆出 `diagnostic_eligible`/`acceptance_eligible`，`diagnostic_only` 永不计入 acceptance/delivery coverage；`ACCEPTANCE_PURPOSES` 仅含验收/交付用途；服务端策略强制 elephant/horse/chariot/farmer 为 `binding_required`，`_binding_diagnostic_valid()` 要求 `passed/validated` + 内容 SHA/bytes + 规则版本匹配；covered 行 blockers 清空；`_summary.delivery_ready` 仅当所有验收行/诊断行无 blockers、验收记录无 structural blockers、且无重复组时为 true（不再仅凭 diagnostic_only 或带阻断诊断行误报交付就绪）。
- **R11-B3-03-R2 真实恢复入口**：InspectView 顶部全宽治理 banner 首屏显示状态、资产 ID/版本/SHA、唯一性/来源授权/诊断/类别覆盖、中文阻断原因与底账统计；真实表单调用 `PUT /api/assets/{id}/governance`（含 category/role/purpose/diagnostic_policy/source 与 authorization 状态/引用/说明及显式负责人确认）；tagged 阻断可登记或 `DELETE /governance/tags`；registered 阻断打开预填表单，取消登记后若仍有 tag 明确提示并给移除入口；`diagnostic_only` 单独显示“仅诊断登记”。1440×849 下监督 `ui_gap_probe` 治理卡 `top=178.125/bottom=379.297/visible=true`，主按钮展开 11 个可编辑控件，0 browser error。
- **验证**：`test_round11_batch3.py` 17 项红测 `Ran 17 tests in 5.650s — FAILED (failures=8)` → 绿测 `Ran 17 tests in 6.285s — OK`；新增 `delivery_ready` 与 `diagnostic_only` 版本绑定 2 项边界回归均先失败后通过；当前 `Ran 19 tests in 6.977s — OK`。完整 `run_tests.sh` → **Ran 274 tests in 653.801s — OK（0 skipped）**，Vite **108 modules / 1.12s**；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`（Blender 5.3.1 + Godot 4.8，临时 workspace，未误伤普通资产）；Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK`、`ROUND11_BATCH2_PRECONDITION_UI_OK`、`UI_SMOKE_OK`（18 屏/0 error）；监督 `version_action_probe`/`refresh_probe`/`logic_probe`/`delivery_purpose_probe`/`ui_gap_probe` 复跑通过；真实底账 9 路径/7 唯一 SHA/2 对重复/0 eligible/9 验收类 blocked/3 诊断项保留/`delivery_ready=false`。
- **状态/边界**：R11-B3-01/R11-B3-02/R11-B3-03 均**整改中 / 待监督独立复验**；独立建筑/战象躯干/象鼻/无骑手战马/战车/剑/盾/剑鞘/宽衣农民均为**缺样阻塞**，现有 9 份文件来源/授权仍 `missing`；用户两份原 GLB SHA 未变；未 commit/push、未改 `.supervision/`；未调用收费 API/安装 TRELLIS.2、未实机 Blender 4.3.2；证据 `docs/warfire_asset_studio/evidence/round11_batch3_1/`。

> **历史当轮记录（批次 3 状态，后续由批次 3.1 推进）**

## 第十一轮收尾批次 3 状态（2027-01-01，整改中 / 待监督独立复验）

- **R11-B3-01 内容指纹底账**：`asset_governance.py` + `resources/test_asset_ledger.json` 每次重算实际 SHA-256/字节数，内容寻址诊断缓存校验 `content_sha256/bytes/rule_version`；复制、改名、硬/软链接、资产根未登记文件按实际 SHA 识别；同 SHA 多类别一律冲突并清空 `effective_category`、全部不可计数；文件替换/篡改返回 `sample_sha_mismatch` 并禁止沿用旧诊断或资格。
- **R11-B3-02 覆盖矩阵**：9 个验收 requirement（独立建筑、战象躯干、战象象鼻、无骑手战马、战车、剑、盾、剑鞘、宽衣农民）+ 3 个保留诊断项（剑盾兵、士兵、Meshy 52 骨）；真实底账 9 路径/7 唯一 SHA/2 对重复/0 可计入覆盖/9 验收类 blocked/3 诊断项 diagnostic_only；现有 9 份文件来源/授权均 missing，缺样类别全部 `sample_missing`。稳定码：`sample_missing`、`sample_source_missing`、`sample_authorization_missing`、`sample_duplicate_content`、`sample_category_conflict`、`sample_category_unconfirmed`、`sample_sha_mismatch`、`sample_diagnostic_missing`、`sample_diagnostic_failed`。
- **R11-B3-03 门禁/API/UI**：DB schema 11 新增 `asset_governance_registrations`；API 新增 `/api/governance/ledger`、`/api/governance/summary` 与 `/api/assets/{id}/governance` GET/PUT/DELETE；`batch.precheck_row`、`_operation_precondition_decided`、`plan_jobs` 共用服务端治理决定；注册/tag/`coverage_mode` 才进入门禁，普通资产不受影响；`coverage_mode` 批次有治理阻断时在创建 job 前 409，无 job/version/pointer/cache 变化；InspectView 增加唯一性/来源授权/诊断/缺样治理卡、直接中文原因、唯一恢复入口、刷新与取消登记，BatchView 恢复时选中资产进入 Inspect。
- **验证**：`test_round11_batch3.py` 9 项红测 `Ran 9 tests in 0.620s — FAILED (failures=3, errors=6)` → 绿测 `Ran 9 tests in 5.355s — OK`；`p2_batch + round11_batch2 + round11_batch3` 定向 29 tests 67.919s OK；完整 `run_tests.sh` → **Ran 264 tests in 657.278s — OK（0 skipped）**，Vite 108 modules / 1.07s；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK` 与 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK`/`ROUND11_BATCH2_PRECONDITION_UI_OK`；用户两份原 GLB SHA 未变。证据 `docs/warfire_asset_studio/evidence/round11_batch3/`。
- **状态/边界**：R11-B3-01/R11-B3-02/R11-B3-03 均为**整改中/待监督独立复验**；缺样类别为**缺样阻塞**；未调用收费 API/安装 TRELLIS.2、未实机 Blender 4.3.2、未对缺失类别冒充实机诊断；结构诊断不等同实机绑定/人工美术验收。

> 监督结论更新（2027-01-01）：批次 2/2.1、R11-B2-01/R11-B2-02、R10-18-R1/R10-19 已由监督方独立复验通过/关闭；以下批次 2 记录保留为历史。

## 第十一轮收尾批次 2 状态（2026-12-31，整改中 / 待监督独立复验）

- **批次 2 残余（R11-B2-01/R11-B2-02，待监督独立复验）**：`batch.py` 的阶段/配置指纹纳入模板、动作、装备定义/socket/握持/外部依赖版本与内容哈希，`retry_row` 对 `config_hash` 变化按阶段及下游安全失效；`active_asset_version_job()` 成为 `plan_jobs`/`retry_row`/`retry_precondition`/非 batch retry API 与渲染重试共用的同资产版本 busy helper，409 + `X-WAS-Precondition-Code: asset_version_busy` + `/tasks` `wait_refresh` 恢复入口，不新建 job/不改 job/row；`TasksView` 恢复入口实际刷新。红测 `Ran 12 tests in 7.213s — FAILED (failures=10)`，绿测 `Ran 12 tests in 7.878s — OK`；真实 Chrome 新增 busy `wait_refresh` 场景通过（`/tmp/was_round11_batch2_ui_busy_refresh.png`）。
- **唯一权威前置判定**：`batch.py` 的 `operation_precondition()`、`precondition_bundle()`、`retry_precondition()` 与 `precheck_row()` 统一覆盖源版本/类别/终态 multi-armature/同骨架多 skin pending、无骨架/未绑定、candidate/estimated、rest 缺失/签名/哈希、manifest/引用、动作/模板/joint/装备、换版等；API 无效请求在 job/Blender 前返回 409（`X-WAS-Precondition-Code`），无版本/指针/缓存变化。工具依赖按 `inspect`（无工具）、`static_export`（仅 Godot）、动态作业（Blender 5.3.1 + Godot 4.8）拆分。
- **批量恢复**：失败行保持显式重试、checkpoint 按 rig/equip/action 指纹局部失效、`recover_interrupted_jobs` 原子同步 row/counts/state、`source_version_superseded` 换版失效、损坏缓存不复用；单件/批量/恢复 UI 使用同一服务端 `preconditions` / `recovery` / `retry_precondition`，无效主按钮禁用并显示直接原因与唯一恢复入口。
- **真实执行**：`tests/round11_batch2_recovery_probe.py`（Blender 5.3.1 + Godot 4.8，临时 workspace）通过六行 5/1、罗马排除后 ready 3→2、换模板仍排除、华夏换剑单行保留 `elbow_test`+`idle`、玛雅补盾失败续跑、阶段边界取消/重启中断、损坏缓存 v0003 与旧快照 409；`round11_batch2_precondition_ui.py` 与 `ui_smoke.py` 通过。
- **回归与状态**：`run_tests.sh` → **Ran 255 tests in 696.342s — OK（0 skipped）**，Vue **108 modules / 1.53s**；批次 2 的 249 项基线全部保留，新增本批 6 项残余回归。R10-18-R1、R10-19 已由监督方独立复验通过/关闭；R11-B2-01/R11-B2-02 及本批统一前置与批量恢复仍为**整改中/待监督独立复验**，等待监督方重新冻结快照独立复验，不自行关闭。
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
