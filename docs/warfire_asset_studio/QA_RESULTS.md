# Warfire Asset Studio V1.0 · QA 与验收结果

> 2026-12-31 · WAS-051 专项复测。Linux Chromium + Playwright，前端 npm run build 通过。帮助弹窗上方同时显示三条通知，其中一条含 128 个汉字。1440×900、860×780、480×800 下内容高度分别为 161、177、258 px，无通知区裁切，逐条命中测试、悬停超过原超时、点击关闭均通过。860 px 宽导入 mannequin_rig.glb 后，资产、生成、骨架、检测、装备、骑乘、动画、导出、阵营色、任务、对比的目标面板可见。批量页首次因独立浏览器上下文丢失选择进入空态，同一上下文重新选取资产后步骤面板为 776×746 px。未测原生 Mac WebView。

> **2026-12-29 · 新增独立复核**　历史结果仅适用于原构建。WAS-018 多选应用、原地播放及 WAS-051 窗口可达性需重新签收。当前审计样本、234 个函数的全量结果、后续 48 项定向复测及 79 条交付要求逐项结论另附。 [审计报告与清单](FINAL_AUDIT.md)

> 逐项工作副本：`docs/warfire_asset_studio/acceptance_results.csv`（原约束文件 `WarfireAssetStudio/ui/checks/acceptance.csv` 与 `docs/04_QA.csv` 保持只读）。以下状态只基于实际执行证据，不用界面存在代替功能通过。
>
> **当前状态（2026-12-31 第十一轮收尾批次 2：统一前置条件 + 批量恢复整改中/待监督独立复验；R10-18-R1、R10-19 已由监督方独立复验通过/关闭；R10-02/03/11/13/17 保持已关闭）：完整 `run_tests.sh` → **249/249 OK（684.759s，0 skipped）**；前端 vue-tsc 通过、Vite **108 modules / 1.14s**；真实 Mac `ROUND11_BATCH2_REAL_PROBE_OK`（六行/华夏换剑/玛雅补盾/取消/中断重启/损坏缓存/换版，Blender 5.3.1 + Godot 4.8）；真实 Chrome `ROUND11_BATCH2_PRECONDITION_UI_OK`、`UI_SMOKE_OK`（18 屏/0 error）；未 commit/push、未改 `.supervision/`，用户两份 GLB SHA 未变。**


## 第十一轮收尾批次 2 QA（2026-12-31，整改中 / 待监督独立复验）

- **自动质量**：6 个批次 2 新回归覆盖 409 不建 job/不增版本/指针/缓存、rest/candidate/estimated/manifest/终态/换版、工具依赖、检查点过滤、中断恢复、手工动作保护；红测 `Ran 6 tests in 1.495s — FAILED (failures=1, errors=5)` → 绿测 `Ran 6 tests in 5.785s — OK`；全量 `Ran 249 tests in 684.759s — OK（0 skipped）`，Vue typecheck/Vite 通过（108 modules）。
- **真实管线**：`round11_batch2_recovery_probe.py` → `ROUND11_BATCH2_REAL_PROBE_OK`；六行 5/1、排除罗马后 ready 3→2、换模板保持排除；华夏换剑只改该行并保留 `elbow_test`+`idle`；玛雅补盾失败重试 attempt 2、单 equip 版本；阶段边界取消与重启中断不重复发布；损坏缓存 `cache_hit=false` 发布 v0003；旧快照 `source_version_superseded` 409。
- **真实 UI**：`round11_batch2_precondition_ui.py` → `ROUND11_BATCH2_PRECONDITION_UI_OK`（主按钮禁用、直接原因、唯一恢复入口与 1440×849 几何）；`ui_smoke.py` → `UI_SMOKE_OK`（18 屏/0 error）。
- **状态与边界**：本批仍为**整改中/待监督独立复验**；技术通过不等同人工美术验收。未实机 Blender 4.3.2、未调用收费 API/安装外部权重/TRELLIS.2、未做长时压测；ad-hoc 仅本机内部使用，对外分发合规暂缓。

- **第九轮 R9 整改自测（待监督独立复验）**：
  - **R9-01**：`rig_fit.py` + `bind_template.py` 网格驱动解剖拟合与 `anatomical_fit` 门禁；`pipeline.py` rig 缓存键/manifest 纳入 `rig-anatomical-fit-v1`，低置信度 `needs_manual_rig_review` 无版本/pointer/cache。`test_round9_anatomical_fit` 7/7：textured/white/mannequin + 3 种比例/姿态参数人形真实绑定形变通过；真实 API textured rig 发布 v0002/写指标/同参 cache_hit；低置信度 API failed 仅 v0001 无 v0002/pointer；原用户 GLB SHA 不变。
  - **R9-02**：`bone_edit` job/API、候选人工确认、`bone_edit.py` 真实重算/迁移权重并复跑全片段 Godot；前端实体八面体骨段/球形关节/末端手柄/分色/X-ray/标签、AnimationView 显式骨骼叠加；标签复用既有中文骨骼名映射，字体 27→36px 并启用 Sprite 透视缩放，相机拉近时文字同步变大；选中骨标签移至模型外围并用箭头指向标签，底部权重/编辑说明移至工具栏按钮下方。骨骼编辑取消 X/Y/Z 轴按钮，屏幕平面自由拖动、空白拖动旋转视角/滚轮缩放、默认“贴合模型”取鼠标射线前后表面中点吸附进肢体内部（可关闭自由调深度），拖动时右侧参数实时刷新、松手单次撤销；`BoneNumberField.vue` 自定义 ▲/▼ 单按钮替代原生 number spinner，滚轮只滚面板。`test_round9_bone_edit` 4/4（36.915s）；`round9_bone_editor_ui.py` 真实 Chrome `ROUND9_BONE_EDITOR_UI_OK`（标签“右前臂”64.57×30.71px→放大 84.33×40.11px、外置 callout 横向 255.23px/箭头 86.32px 且放大不越界、底部说明 `below=true/overlap=false`、拖关节实时值/单次撤销、空白拖动投影移动 13.21px、步进单次 -0.49→-0.48 等待不跑值/恢复 -0.49、1440×900/480×800/浅色、0 error）；前端 typecheck/Vite build（101 modules）通过。
  - **R9-03/R9-04**：UniRig/Kimodo `home_missing` 两页均显示“未安装/未配置”，9 个 reason_code 正确映射，仅真实 `weights_missing` 显示“缺少模型权重文件”；可选工具 3 行在 1440×849/1024×768/820/480 与浅色全部可见/可滚动，`round9_settings_ui.py` → `ROUND9_SETTINGS_UI_OK`，`test_supervision_environment.py` 18/18 OK。
  - **R9-05**：默认 Release 产物固定为 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`，无需 zip/dmg/解压/安装器/终端直接双击；`test_round9_portable_app_delivery.py` 4/4。最终重建 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、Tauri 85.27 MiB/磁盘 92M、严格签名与 dist `package_verify --smoke` 通过；源码→dist→可选安装后端 33/33 同步；复制到临时 Downloads `.app` 以 `open -na` 实际启动，内置后端 `127.0.0.1:52495/api/health` 返回 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`，清理 `found=0 residual=0`（`/tmp/was_r9_*`，PACKAGING 第14节）。
  - **回归与边界**：全量后端 discover **`Ran 195 tests in 656.502s — OK`**（旧 180 全保留 + R9 新 15，无 FAIL/ERROR/skipped；真实 Blender 5.3.1/Godot 4.8、渲染/骑乘/双车/轮轴/姿态与两份用户 GLB）；R9-01～R9-05 仍为**整改中/待复验**；已按用户指令本地提交（未 push）、未修改 `.supervision/`；自动拟合/权重迁移对极端拓扑仍需人工复核，未声明正式美术/对外分发完成。

- **第八轮整改历史自测（R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭）**：`godot_verify.py` 以 Godot 实际加载的全部片段为唯一覆盖集合，`expected_action` 只作专项断言；删除名称豁免并按实际证据分类 `skinned_deformation`/`pure_root_motion`/`rigid_articulated_motion`/`zero_motion`，`rule_version=godot-animation-coverage-v2`；`pipeline.py` 全路径传最终动作清单/时长基线，`TOOLCHAIN_SIGNATURE` r6→r7；`apply_actions.py` 保留 QUATERNION 动作并显式重采样至 12fps（保持秒时长），`apply_equipment.py` 保留旋转模式；`environment.py` 显式矩阵仅登记 5.3.1，其他版本 blocked/unverified。修复前 R8-01/02 `FAILED (failures=21)`、R8-05 `FAILED (failures=3)`、R8-06 `FAILED (failures=2, errors=1)`；修复后 R8 新测试 **21/21 OK（173.117s）**、完整后端 **180/180 OK（490.653s）**（旧159全部保留，无FAIL/ERROR/skipped）；真实 Blender 5.3.1/Godot 4.8：原始 mannequin+idle 后 `elbow_test` 1.0s/0.286036m、idle 1.0s/0.035610m，两好片段+idle 全通过，坏保留片段 batch failed 无新版本/pointer/cache，旧 r6 坏 v0002/v0003 不命中并生成正确 v0004；监督探针 `/tmp` 同源复跑全部符合预期；用户 `textured_mesh.glb`/`white_mesh.glb` 真实 rig 仍 passed v0002、输出 SHA 与第七轮一致；真实旧 workspace 只读 inventory 1 资产/3 版本/2 派生版本均需复检（`ROUND8_HISTORY_RECHECK.md`）。内部自测包：`WAS_BUNDLE_VERIFY_OK files=2401 macho=98 sbom_packages=514 bytes=90326331`、`WAS_RELOCATED_SMOKE_OK`、严格签名、安装副本 `package_verify --smoke` 通过、源码同步 31/31；新安装包 App PID 58960/内置后端 58966（`127.0.0.1:52784`）`/api/health` ok=true。
- **R8 历史边界（R8 已由第九轮监督复验确认关闭）**：未实跑真实 Blender 4.3.2；未调用收费 API/长时大批量压测；旧动作显式重采样至 12fps 后形变统计与原 24fps 采样有约 0.253→0.286m 差异（阈值未降低且通过）。当前 R9 拟合/骨骼编辑/前端/便携包证据见本节上方。
- **第七轮独立复验与提交后重建（历史）**：监督方确认原两个畸形变体与全零额外组/仅第 2 组/脱离 skin 等边界变体均 `inspect.ok=false`、导入 HTTP 400、assets/versions/jobs/pointer 均 0；冻结快照后端 **159/159 OK（296.240s）**、R6 回归 8/8、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB 绑定/发布/形变、真实浏览器 UI 13/13、前端 typecheck/build、严格签名与源码同步 30/30 均通过。整改本地提交 `29f25cb57b415f098af7a38701678ff675f88b58`（49 文件：40 修改 + 9 新增；不含 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物、负责人交接包改动；未 push）。提交后重建：前端 build 1.01s、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid、Tauri 85.13 MiB/磁盘 92M；安装到 `~/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留），安装副本 `package_verify --smoke` 通过；工作树/Release/安装包后端 **30/30** 一致；新包 App PID 69033、内置后端 PID 69047（`127.0.0.1:59885`）运行，`/api/health` 返回 `ok=true`。
- **第六轮 R6-01 开发自测（历史，已由第七轮独立复验通过）**：采用方案 A 显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）额外影响集；`glb_inspect.py` 增加多组配对/VEC4/类型与 normalized/数量/有限性/0..1/跨组归一化/非零权重重复关节/绑定 skin 局部索引校验与定位诊断，`has_skin=false`、`rig_ok=false`，`rig.rule_version=skin-binding-v3`；`pipeline.py` 的 `TOOLCHAIN_SIGNATURE` 升为 `was-p2-blender53-godot48-r6` 定向失效旧 r5 缓存。新增 8 项回归，修复前 `FAILED (failures=12)`、修复后 `Ran 8 tests in 1.483s OK`；当轮完整后端 **159/159 OK（300.746s）**（原151全部保留，含真实 Blender 5.3.1 + Godot 4.8 正例与用户 `textured_mesh.glb`/`white_mesh.glb`）；真实 Chrome 导出 UI 回归 **13/13 PASS**。
- **第五轮最终开发自测（历史，2026-12-26）**：完整后端 **151/151 OK（377.013s）**（原100全部保留）；前端 typecheck/Vite build、Rust 8/8、真实128px `UI_SMOKE_OK` 18图/0错误、`FRONTEND_REMEDIATION_UI_OK`、`GENERATION_UI_REGRESSION_OK`、`A11Y_UI_OK`、`ROUND5_EXPORT_UI_OK` 13/13、`ROUND5_LIFECYCLE_UI_OK` 6/6、P0完整性/形变、R5渲染17/17、P5真实Blender/Godot、真实 `textured_mesh.glb` 绑定/发布、安装器19/19+7/7、SBOM内部安全46 checks均通过。当时包 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90274433`；该结果为第五轮历史自测，其中除 R5-01 外已由监督方第六轮独立复验通过，R5-01 残余见 R6-01。



## 第十一轮收尾批次 1 QA（R10-18-R1 + R10-19，2026-12-30，整改中 / 待监督独立复验）

- **基线**：`Age-of-Warfire-was-batch0`（`was-final-audit-batch0`，HEAD `8597122`）保留批次 0/0.1 的 43 文件与默认 TMPDIR 夹具修复，不另起基线；未 commit/push、未改 `.supervision/`、未改用户原始 GLB、未调用收费 API/上传/TRELLIS.2。
- **R10-18-R1**：`glb_inspect.py` 的 `terminal_multi_skin_assembly` 改为按已引用 skin 的 joint node 集合判定：同 armature 全量/子集多 skin（metadata-free）不再误判终态，进入 infer/recovery → `estimated=true/pending` 候选、latest 不变，人工确认后可派生；真实多 armature 组合及 R10-03 同名不同 node/重复 joint/额外 joint 继续 fail-closed 拒绝。
- **R10-19**：`subprocess_env.py` 统一 `blender_script_command()`，在 `pipeline.py` 三个 Blender 调用入口和 `mounts.py` `_run_blender` 的 `--python` 前注入 `--python-expr "import sys; sys.dont_write_bytecode=True"`；10 个 Blender adapter 顶部设置 `sys.dont_write_bytecode=True`。`package_verify.py --smoke` 复制完整 `.app` 到临时目录，使用 bundle 内 `mannequin_static.glb` 运行真实 bundled backend rig（Blender 5.3.1 + Godot 4.8），核验任务成功、bundle 文件集合/哈希不变、0 pyc、strict codesign、`verify_tree`；`build_app.sh` 预发布与 dist 阶段均运行。
- **实跑**：红测 R10-18 `2 tests FAILED (failures=3)`、R10-19 `6 tests FAILED (failures=11, errors=3)`；修复后分别为 `14.484s OK`、`1.084s OK`。完整 `run_tests.sh` → **Ran 243 tests in 700.115s — OK（0 skipped）**，`vue-tsc` + Vite **108 modules / 1.12s**；真实 Chrome `UI_SMOKE_OK`（18 屏/0 error）；Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）。
- **Release/安装**：`dist/Warfire Asset Studio.app` 92M（`WAS_BUNDLE_VERIFY_OK files=2406 macho=98 symlinks=0 sbom_packages=514 bytes=90773011`、`WAS_RELOCATED_BLENDER_BIND_OK ... digest=d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177 pycache=0`、`WAS_RELOCATED_SMOKE_OK`）；`~/Applications/Warfire Asset Studio.app` 安装副本实际 rig 任务前后均为 2406 files / digest `adefe8cf5fcbed8d1d8efe6eedb0c9fb01485c3eff106cac2ec0c31d55c50b42`、0 pyc、strict codesign 和 `package_verify --smoke` 通过；源码→Release→安装 **35/35**。
- **状态/边界**：**R10-18-R1、R10-19 整改中/待监督独立复验**，不得自行关闭；R10-02/R10-03/R10-11/R10-13/R10-17 已关闭项保持关闭。`.app` 自动 smoke 实际覆盖 bind；`bone_edit`/`extract_rest_record`/render 的 bundle 内迁移任务未单独跑（其命令构造和 adapter 防护由自动单测覆盖）；未实机 Blender 4.3.2、未做收费 API/长时压测/正式复杂美术人工验收、未做 Developer ID/公证。

## 第十轮最终复验（Final Audit）后续整改 QA（2026-12-29，整改中 / 待监督独立复验）

- 红→绿：修复前 8 个定向用例 **8 FAIL**；修复后 7 个后端专项 **Ran 7 tests in 27.286s OK**，R10 合同+便携 **40/40 OK（95.846s）**。
- R10-03：metadata-free 第二 skin 同名 `hips`（node[20]）候选校验返回 identity errors，`recover_rest_record_from_bind_report=None`；内嵌版本 `inspect.ok=false/invalid`；无版本/指针/缓存。
- R10-11：单类别 `arm_left→arm_right`、`arm_left→leg_left`、`custom_left→arm_right`、未分类→手臂迁移均被 guard 拒绝；清理既有跨肢权重允许；20k 网格仅处理 57 顶点、失败注入原权重不变。
- R10-02/R10-13：coordinate-only 篡改 `hand.R.tail` +0.146714m 恢复为 `estimated=true/provenance=bind_report_unverified/tail_source=bind_report_unverified`，`rest_confirmation_required=true/pending`；有效 embedded/authored exact 保持通过；v4 缓存不再命中（v5）。
- R10-17：README 状态与数字同步，后续新增测试断言防漂移；`test_round9_portable_app_delivery` 通过。
- R10-18：真实 compose CLI/UI 产物 `2 skins/29 joints/rest_metadata=missing` 标为终态；`terminal_output=true/derivation_allowed=false`，派生入口在 Blender 前拒绝，`UI_SMOKE_OK` 验证终态提示可见。
- 最终实测：完整 `run_tests.sh` → **231/231 OK（708.045s，0 skipped）**；前端 Vite **103 modules / 3.49s**；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）；真实 Chrome 全组与 `UI_SMOKE_OK`（18 屏/0 error，含组合终态边界提示）；Release `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`、strict codesign/双 smoke/35/35 源码同步；安装版 App PID 87558 / backend PID 87579 / `127.0.0.1:53707`，`/api/health` ok=true；未 commit/push、未改 `.supervision/`，用户两份 GLB SHA 未变。
- **状态**：R10-02/R10-03/R10-11/R10-13/R10-17/R10-18 仅“整改中/待监督独立复验”；不自行关闭。

## 第十轮独立复验（Re-audit）后续整改 QA（历史，上一轮；以顶部最终复验为准）

- 监督依据：`.supervision/ROUND10_REAUDIT_REPORT.md`、`ROUND10_REAUDIT_ISSUES.md`、`HANDOFF_ROUND10_REAUDIT.md`、`TEST_MATRIX_ROUND10_REAUDIT.csv`；已关闭项 R10-01/04/05/06/10/12/14/15 与 R9-03/04/05 保持关闭；R10-02 主路径通过，恢复字段残余并入 R10-13 待复验。
- 最终自测：完整 `apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 231 tests in 661.590s — OK（0 skipped）**；`vue-tsc --noEmit` + Vite build **103 modules / 1.08s**。`test_round10_supervision_contract` 7/7、`test_round10_topology_contract` 8/8、`test_round10_rest_contract` 21/21。
- 关键回归：R10-03 extra independent skin（有/无 metadata）`inspect.ok=false/status=invalid/candidate_record_skin_uncovered`；R10-16 六种静态 kind `mesh_repair` 全部 passed、legacy skinned 仍 fail；R10-07 关闭 draftCount=0、重开无旧 undo/subtree、dirty confirm disabled；R10-08 z90/-z90/nested mirror 重复一致；R10-09 scale .5 `shared` gap 7.5e-05 / scale2 `detached` gap 1.2e-04；R10-11 `local_vertex_envelope` 20k 网格仅处理 57 顶点 <5s、失败注入原权重不变、equal-count/left-right/arm-leg 串权均拒绝；R10-13 connection/provenance/actual-map/transform_axes/recovery 矛盾全 fail-closed。
- 真实 Blender 5.3.1/Godot 4.8：`ROUND10_REST_ROUNDTRIP_OK`（未动端点/共享间隙 0.0m，elbow_test+idle 全覆盖）；`test_p5_mounts` 11/11、`test_round5_mounts` 8/8、P2/P3/P6/R8 链绿。真实 Chrome：`ROUND10_SKELETON_EDITING_UI_OK`、`ROUND10_POSE_PREVIEW_UI_OK`（root scale .5/2、z90/-z90/nested）、`ROUND10_THICK_SNAP_UI_OK`（ambiguous=true、depth 4.506845 锁定）、`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`。用户 `textured_mesh.glb` SHA 31ba…efe8、`white_mesh.glb` SHA 2269…1291 未变。
- Release：`WAS_BUNDLE_FINALIZED packages=514`、`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.46MiB/92M；dist+installed strict codesign、双 `package_verify --smoke`、源码同步 35/35（self-test 4/4）通过；安装版 App PID 45483 / backend PID 45507 / `127.0.0.1:60660`，`/api/health` `ok=true,name=Warfire Asset Studio,version=1.0.0-p1,paid_cloud_enabled=false`。
- **状态**：R10-03、R10-07、R10-08、R10-09、R10-11、R10-13、R10-16 仅“整改中/待监督独立复验”，等待监督方冻结快照复验后决定关闭；未 commit/push；未改 `.supervision/`；未实机 Blender 4.3.2、方案 A 拒绝多组 JOINTS/WEIGHTS、未调用收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批、ad-hoc 仅内部、历史坏版本不自动清理。

## 第十轮独立复验整改最终 QA（R10-01～R10-15，2026-12-29，整改中 / 待复验）

- 合同/拓扑：`test_round10_rest_contract` **19/19**、`test_round10_topology_contract` **8/8**、`test_round10_supervision_contract` **6/6**；覆盖 S0 派生闸门、签名/恢复、多组 JOINTS/WEIGHTS、exact rest coverage、IBM 0/17/19/NaN/row4/inconsistent/冲突 v2/mixed、wrapped 父节点 preserve/local/full、0.05/0.15/0.5mm 边界、模板缓存键、跨肢 guard。
- 完整后端/前端：`apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 228 tests in 600.813s — OK（0 FAIL/ERROR/skipped）**；随后 `vue-tsc --noEmit` + Vite build **103 modules / 1.05s**。含真实 P2 preview/formal、P3 96 帧渲染、P4 离线契约、P5 11/11 骑乘/轮轴/形变、P6 draw_weapon/权重/修复、R8 多片段全覆盖、R9 用户 GLB 绑定/形变/骨骼编辑。
- 真实 Blender/Godot：`ROUND10_REST_ROUNDTRIP_OK`（Blender 5.3.1 + Godot 4.8；未动端点/共享间隙 0.0m；elbow_test+idle 全覆盖；原件 SHA 不变）；`test_p5_mounts` 11/11 真实 compose/多骨架/轮轴；`test_p6_remediation` draw_weapon helper rest record 全链通过。
- 真实 Chrome：`ROUND10_SKELETON_EDITING_UI_OK`（Esc/pointercancel/redo、dirty guard、策略复位、X-ray 遮挡/姿态 brush disabled）；`ROUND10_POSE_PREVIEW_UI_OK`（不等长 IK lengthError=0/lowerLength=3、NaN/Inf、scale 0.01/0.1/1/10 与后端拓扑/offset 逐项一致、480px）；`ROUND10_THICK_SNAP_UI_OK`（textured 临时副本 thickness=0.208941、candidates=3、**overlap_ambiguous=true**、两次 depth 4.506845→4.506845、用户 SHA 31ba6714…efe8 不变）；`ROUND10_LEGACY_CONFIRM_UI_OK`、`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`（18 screens，0 browser error）。
- 内部 Release/安装：`WAS_BUNDLE_FINALIZED packages=514`；`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90625921`；`WAS_RELOCATED_SMOKE_OK`；Tauri 85.45MiB/磁盘92M；dist 与 `~/Applications/Warfire Asset Studio.app` 严格 codesign valid、两份 `package_verify --smoke` 通过；源码→Release→安装后端 **35/35**（self-test 4/4，`generation_sha256=402dd04d…d3888e5`）；新安装副本已启动（App PID 69458/backend PID 69482/127.0.0.1:62478，`/api/health` ok=true/version=1.0.0-p1/paid_cloud_enabled=false）。
- **状态/未验证边界**：R10-01～R10-15 与 R9-03/04/05 仅“整改中/待监督独立复验”；未实机 Blender 4.3.2；方案 A 显式拒绝多组 JOINTS/WEIGHTS；未做收费 API/上传/TRELLIS.2/长时压测/正式复杂美术人工审批；ad-hoc 仅内部使用，未做 Developer ID/公证；历史坏版本不自动清理；未 commit/push，未修改 `.supervision/`。

> 以下为第十轮中间 QA（214 项）历史记录，已被上方 228 项最终整改 QA 取代。

## 第十轮整改 QA 记录（2026-12-29，开发自测，整改中 / 待复验）

- 专项：`test_round10_rest_contract` 11/11、`test_round10_topology_contract` 8/8；完整 `run_tests.sh` **Ran 214 tests in 532.028s — OK（0 skipped）**；前端 `vue-tsc` + Vite build 103 modules。
- 真实流程：`ROUND10_SKELETON_EDITING_UI_OK`（颈根 32 px、骨盆双端 27.81/28.20 px、双髋宽度保持、子树 17.99 px、镜像 9 px/两次撤销、Esc 取消、8 px hit/28 px miss、球 11 px/pick 20 px、正侧背/聚焦）；`ROUND10_POSE_PREVIEW_UI_OK`（4 项共享向量、FK、IK 可达 77.643°/误差 3e-8/4e-8 m、过远 5°/过近 150°、指针拖动、版本数不变、隔离 2 骨）；`ROUND10_THICK_SNAP_UI_OK`（`textured_mesh.glb` 临时副本厚度 0.208941 m、3 候选、锚点深度差 0.045317 m、单步撤销、原件 SHA 不变）；`ROUND10_LEGACY_CONFIRM_UI_OK`；`ROUND10_REST_ROUNDTRIP_OK`（未动端点/共享间隙 0.0 m、elbow_test+idle 全片段 Godot）；`ROUND9_BONE_EDITOR_UI_OK`、`ROUND9_SETTINGS_UI_OK`、`UI_SMOKE_OK`。
- 内部 Release：`dist/Warfire Asset Studio.app` 92M（85.41 MiB Tauri bundle），`files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90590471`；`WAS_RELOCATED_SMOKE_OK`；dist/安装副本严格 `codesign` 通过，安装副本 `package_verify --smoke` 通过；源码/Release/安装后端 **35/35** 匹配（自测 4/4）。ad-hoc 仅本机内部使用。
- 未验证/限制：提示词 3/4、52 根精细模板、手指/指缝（18 骨无手指）、新拟合阈值、Blender 4.3.2、正式复杂美术人工验收、收费 API/上传/TRELLIS.2、对外分发合规；原件只读。状态：**整改中 / 待监督独立复验**。

## 第三轮开发方隔离自测证据（2026-12-26；R4 已复验核心通过）

- 后端全量：隔离副本 `/tmp/was_round3_isolated_20261226_a` 中 `scripts/run_tests.sh` → **100/100 OK（198.737s）** + Vue typecheck/Vite build；覆盖 P1 9、P2 7、P3 6、P4 12、P5 11、P6 4、Round2 13、Round3 8 与监督/工具/恢复回归。
- 真实浏览器冒烟：`tests/ui_smoke.py` → `UI_SMOKE_OK`，18 张截图，浏览器错误 0。
- 前端整改专项：`tests/frontend_remediation_ui.py` → `FRONTEND_REMEDIATION_UI_OK`，480px 13 路由；pre-reload 渲染循环 93/93 最终 0、音频 1/1、blob 3 活跃、disposedModels=35、compare_perf_paused_keyboard=true、Settings recheck 500 不报成功、浏览器错误 0。
- Generation 专项：`tests/generation_ui_regression.py` → `GENERATION_UI_REGRESSION_OK`，5 张截图，providers/groups 初始化门禁、上传无部分组、拆并锁绕过拒绝、`created_model_id=ark_hyper3d`、0 错误。
- P6 专项：`tests/p6_remediation_ui.py` **连续 4/4**（每次全新临时 workspace/chrome profile，各 6 张截图、0 浏览器错误）；`footman` 始终 2 refs、`footman 拆分` 最终 0 refs；修复/权重/收剑/拼版/四窗全部通过。
- 内存/性能：`tests/memory_probe.py` → `MEMORY_PROBE_OK`（5 标签×20 切换，JS 堆 10,252,536→10,565,608 B，增长 313,072 B/最大 316,204 B；Chrome RSS 1163.72→1168.03 MB、后端 67.14→67.16 MB；切换平均 12.71ms/最大 22.06ms；RAF 65/65 最终 0、blob 5/5、0 错误）；`tests/performance_probe.py` → startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 渲染 15.363s、compose 3.397s、峰值 RSS 80.6MB，四状态 passed。
- 可访问性：`tests/a11y_ui.py` → `A11Y_UI_OK`；浅/深语义对比、模态焦点陷阱/inert/恢复、F/Space/`?`/Esc（输入框排除）、Toast 焦点恢复、移动抽屉 48px 命中、Compare 键盘切窗、Tasks 图标/键盘/ARIA、合法 tab 语义全部通过，浏览器错误 0。
- 监督定向/对抗探针：**9/9 PASS**（旧 8 个 + `round3_render_cache_bypass_probe.py`）；Cargo 许可回归 **16/16**（377/377 crate resolved、missing=0、SBOM 514 包）；安装回滚故障注入 **7/7**；源码/包同步自测 **4/4** 且主工作区/隔离副本均 **30/30** 文件 SHA-256 一致。
- 可安装包：`apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`（**85.16 MiB / 磁盘 92M**，2382 文件/98 Mach-O/514 SBOM packages/377 Cargo crates，613 许可文件 + 36 metadata 记录；严格 `codesign --verify --deep --strict`、迁移启动冒烟、`package_verify --smoke`、安装副本验签与安装回滚通过；已安装到 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`）。

## docs/04_QA.csv 逐项结论

| 编号 | 状态 | 实际与证据 |
|---|---|---|
| 01 离线启动/无云请求 | 通过 | 本地模拟默认关闭外联；UI smoke、后端测试均未发出真实云请求；`paid_cloud_enabled=false`。 |
| 02 UniRig/Kimodo 禁用 + 本地回退 | 通过 | 环境探针诚实显示 blocked/not_configured；模板 + Blender 自动权重可用；P1 environment 测试。 |
| 03 静态人偶绑定/屈肘/Godot | 通过 | P1 端到端 18 骨/18 bind/65°±0.5°；Godot 4.8 真实导入。 |
| 04 已有动画 GLB 复用 | 通过 | P1 既有绑定字节保持/贴图/动画验证；`test_textured_existing_animation_keeps_bytes_and_skips_rebind`。 |
| 05 静态建筑旁路 | 通过 | `static_export` 跳过绑骨/动作并 1 方向 1 帧；P1/P3 测试。 |
| 06 取消修复后重启 | 通过 | 中断任务启动标记 `interrupted`，重新排队复用检查点不重复发布；P1 restart 测试。 |
| 07 运行中中断恢复 | 通过 | `test_restart_retry_resumes_checkpoint_and_does_not_duplicate_version`。 |
| 08 批次 6/5/3/2/1 | 通过 | `test_batch_fixture_counts_exclusion_overrides_and_row_round`，忽略 fixture.expected 计算。 |
| 09 排除罗马剑士后切模板 | 通过 | 同测试：排除保持且配置指纹按预期变化。 |
| 10 只改华夏剑士武器 | 通过 | 同测试：仅该行指纹变化，其余行不变，不新增绑骨写入。 |
| 11 玛雅战士补盾只处理该行 | 通过（派生快照） | `row-rounds` 生成单行新快照并重新预检；原批次不变。 |
| 12 只勾动作且无骨架 | 通过 | 行状态 blocked/missing_rig_for_downstream；不会偷偷绑骨。 |
| 13 手腕/收剑/挂点切换 | 通过 | 装备 100% 跟随检查与 `socket_switch` 事件既有通过；新增 `draw_weapon` 固定辅助骨逐帧烘焙，其他动作继续跟手、切换帧保持世界姿态、随后对齐 `sheath.R`；真实 Blender 重导入切换帧矩阵误差约 5×10⁻⁷，Godot 与浏览器候选预览/发布通过。 |
| 14 96 帧双通道/锚点 | 通过 | P3 后端测试 8×12 基础帧 + 8×12 遮罩；最小遮罩 IoU≥0.90，统一锚点 56/56（64px 测试）或共享质量门禁。 |
| 15 只改音效不重渲染 | 通过 | P3 测试：manifest 事件/音效更新，atlas/mask SHA 不变。 |
| 16 八阵营色共享图集 | 通过 | Godot 验收 8 色只改 shader uniform，共享图集资源不变。 |
| 17 TRELLIS 多图/提示词阻止 | 通过 | P4 契约测试：阻止并保留草稿；切换模型后草稿仍在。 |
| 18 双击/提交超时 | 通过（模拟） | 幂等键返回同批次；模拟超时进入 unknown，`submit_count==1`，不重发。 |
| 19 已获远端 ID 后重启 | 通过（模拟） | 新 transport 只查询/下载，`submit_count==0`。 |
| 20 未授权后处理/外传拒绝 | 通过（契约/模拟） | 仅静态建模操作可路由；下游操作无入口；测试无真实网络请求。 |
| 21 真实单件付费调用 | 未实测/待授权 | 按成本约束开发/自动测试禁止真实请求。Ark 已收紧为仅参考图→静态 GLB（纯文字拒绝），完成请求体/HTTPS 参考图 URL 安全下载/固定查询源/安全下载无网络回归与凭据不落盘检查；live 请求优先使用原始 HTTPS `image_url`。真实单件与本地上传 `data:` 图片兼容性仍未实测。 |
| 22 骑手切换三载体 + 容量 | 通过 | P5 测试同一骑手创建马/象/车组合，第三乘员拒绝，根运动抑制；双人战车合成 Godot 通过。 |
| 23 后台标签与恢复 | 通过（第三轮自测/待复验） | 关闭标签精确 prune KeepAlive 与 bitmap/undo/audio/object URL；失活停 RAF/音频并释放资源。隔离副本 `memory_probe.py` 5 标签×20 次：JS 堆 +313,072 bytes（最大 316,204）、Chrome 进程组 1163.72→1168.03 MB、后端 67.14→67.16 MB、切换平均 12.71ms/最大 22.06ms、RAF 65/65 最终 0、blob 5/5、浏览器错误 0。 |
| 24 13 页逐图/三尺寸 | 部分通过 | 13 页真实截图与 1280/1440/1920 溢出检查通过；部分高级交互仍为部分实现，人工逐像素美术确认待负责人。 |
| 25 离线安装/旧项目副本 | 部分通过 | Release App 已安装到 `~/Applications`，包内资源启动路径已实测；旧重型栈数据按前期清理决策未迁移。 |

## ui/checks/acceptance.csv 逐项

> **历史台账警告（2026-12-26 第三轮复验）**：`acceptance_results.csv` 的 54 行是首轮验收历史快照（当时把原 7 个部分通过项补为通过）；后续监督复验发现 WAS/SUP2 与 R3-01–13 多处残余/新缺口，因此“54 行全部通过”的结论已被推翻，**禁止作为当前签收依据**。当前事实以本页顶部第三轮隔离复验与 `.development/TEST_RESULTS.md` 为准；待监督独立复验后重新更新逐项台账。

1. **P4 真实付费单件（WAS-021 对应）**：开发/自动测试未发起真实计费请求；Ark 请求体、固定查询源、安全下载与纯文字拒绝已离线验证，本地模拟与双层闸门通过；真实 `data:` 图片上传兼容性待用户在界面主动确认后验收。
2. **正式复杂美术与人工审核**：四足/战象/战车使用明确标记的 `development_fixture` 夹具验证，不用作正式美术；所有样例 `formal_gameplay_asset=false`、人工美术审核 pending，未进入正式 Godot 游戏资源目录。
3. **Tauri 桌面窗口人工验收**：上述新功能已在真实 Chrome + 同一构建/API 链路逐项验证；Tauri `WKWebView` 原生文件夹选择器、关闭弹窗及逐按钮桌面人工体验仍待负责人验收。
4. **性能边界**：Apple Silicon 使用统一内存，本次已实测 JS 堆、Chrome/后端进程组 RSS、切换延迟、四窗 60fps 与生命周期；Chrome 沙箱不暴露独立 GPU 显存分配，长时间浸泡与 Retina 2× 全页压力仍未测量。
5. **监督状态**：**R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；R9-01～R9-05 整改中/待监督独立复验**（`.supervision/ROUND9_*`）；R8-03/R8-04 仅保留第三方 Linux 4.3.2 审计记录、由环境矩阵阻断；第七轮已关闭 R6-01/R5-01 及 R5-02～R5-08、R5-10、R5-11、R4-01～R4-05 保持关闭；R5-09 跨版本实机边界保留；R4-06 对外分发合规暂缓。保留边界：方案 A 显式拒绝任意多组 `JOINTS_n/WEIGHTS_n`、旧动作显式重采样至 12fps 已校验时长/形变、历史坏版本仅只读清单不自动清理、真实 Blender 4.3.2 未实机、未调用收费 API/长时大批量压测、自动拟合/权重迁移对极端拓扑仍需人工复核、正式复杂美术/人工桌面验收未测、ad-hoc 包仅本机内部使用。
