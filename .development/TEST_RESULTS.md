# Warfire Asset Studio · 测试结果记录

> 最近更新：2026-12-27。只记录实际执行过的命令与结果；未执行项明确标注。测试通过不等于监督问题已关闭。
> 当前监督状态：**R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；R9-01～R9-05 整改中/待监督独立复验；不得自行写“完成/关闭”**。R8-03/R8-04 维持只保留第三方 Linux/Blender 4.3.2 审计记录、不开发 4.3.2 兼容；第七轮已关闭的 R6-01/R5-01 及其他已通过项保持关闭；以下第一至八轮记录保留为历史实测。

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
