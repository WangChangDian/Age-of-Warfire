# Warfire Asset Studio · 监督问题修复记录

> 监督问题只能由监督者独立复验后关闭。本文件仅记录开发方修复、证据与“待复验”状态。
> 最近检查：2026-12-27 已读取 `.supervision/ROUND9_REPORT.md`、`ROUND9_ISSUES.md`、`HANDOFF_ROUND9.md`、`TEST_MATRIX_ROUND9.csv` 与 `.supervision/evidence/round9/`；未修改 `.supervision/`。
> 当前状态：**R8-01/R8-02/R8-05/R8-06 已由监督方第九轮独立复验确认关闭；R9-01～R9-05 整改中/待监督独立复验；不得自行写“完成/关闭”**。R8-03/R8-04 维持只保留第三方 Linux/Blender 4.3.2 审计记录、不开发 4.3.2 兼容，由显式环境矩阵阻断未验证版本。第七轮已关闭的 R6-01/R5-01 与其他已通过项保持关闭；R4-06 按内部使用范围暂缓。

## R9-02 用户反馈追加：中文字体与相机缩放跟随（2026-12-27，整改中 / 待复验）

| 关联项 | 根因 | 修改内容与涉及文件 | 实测证据 | 状态 |
|---|---|---|---|---|
| R9-02 | 3D 骨骼标签直接使用英文骨骼 ID；Canvas 字体仅 27px；`SpriteMaterial` 设为 `sizeAttenuation: false`，导致相机拉近时标签屏幕尺寸固定不变 | `frontend/src/threeBoneOverlay.ts` 复用 `utils.ts` 既有 `boneLabel()` 中文映射；Canvas 字体 27→36px，按文本动态计算宽度、最高 2× DPR 绘制；Sprite 改 `sizeAttenuation: true`，世界高度按模型半径 `clamp(radius*0.115, 0.055, 0.16)` 设定，随透视相机缩放自然变大/变小；标签抬升避免压住骨段。`frontend/src/components/GlbViewer.vue` 为真实浏览器回归输出当前选中骨标签文本、屏幕宽高诊断 | `frontend` typecheck 与 Vite production build（101 modules）通过；`round9_bone_editor_ui.py` 真实 Chrome `ROUND9_BONE_EDITOR_UI_OK`：选中标签显示“右前臂”，默认 64.57×30.71px，滚轮放大后 84.33×40.11px（约 1.31×），拉回后恢复；既有拖关节/撤销/步进/视角旋转与 1440/480/浅色回归通过、0 browser error；截图 `02_bone_edit_1440x900.png`、`02a_bone_labels_zoom_1440x900.png` | **整改中/待复验** |

## R9-02 用户反馈追加：选中骨标签外置箭头与底部提示布局（2026-12-27，整改中 / 待复验）

| 关联项 | 根因 | 修改内容与涉及文件 | 实测证据 | 状态 |
|---|---|---|---|---|
| R9-02 | 选中骨标签固定叠加在骨骼中点，容易遮住骨骼；底部 `.weight-legend` 与居中 `.viewer-toolbar` 同为底部绝对定位，窄视口或长说明时互相遮挡 | `threeBoneOverlay.ts` 新增 `ArrowHelper` 世界空间箭头与 `updateSelectedCallout()`：按相机右/上轴与模型屏幕半径计算模型外侧位置，随相机旋转/缩放重算，并限制在画布安全区，箭头从选中骨中点指向标签边缘；`GlbViewer.vue` 每帧在骨骼更新后调用并输出 callout 几何诊断；`RiggingView.vue` 将工具栏与 `.weight-legend` 收入 `.rig-bottom-stack` 纵向容器，按钮在上、说明在下，保留移动端换行 | 真实 Chrome `round9_bone_editor_ui.py`：`boneCalloutVisible=true`，标签中心距模型中心横向 255.23px（模型半径 257.91px），箭头长 86.32px、起点在选中骨段、终点落在标签边界、方向指向标签；滚轮放大后 callout 仍可见且标签未越出画布；底部布局 1440×900 初始/骨骼编辑/480×800 均为 `below=true, overlap=false, buttonOverlap=0`，按钮与说明均在画布内；browser errors `[]` | **整改中/待复验** |

## 第九轮监督整改记录（2026-12-27，整改中 / 待复验）

| 监督编号 | 根因 | 修改内容与涉及文件 | 回归/实测 | 状态 |
|---|---|---|---|---|
| R9-01（S1） | `bind_template.py` 只按整体包围盒/远侧 x 带拉直线并按固定模板比例排布手臂；手脚末端按导入器推断长度越界，质量门禁只验非零形变，错误骨架仍可 `technical_passed`/发布 | 新增 `blender_scripts/rig_fit.py`：按真实网格截面拟合肩/肘/腕/指尖与髋/膝/踝/脚尖；上臂/前臂独立方向与长度；正交截面半径识别腕，中心线曲率/两段回归识别真实肘弯，直臂用实测肩腕跨度先验；手/脚末端由真实网格截断。`bind_template.py` 输出 `anatomical_fit`：终端越界、关节中心线偏差、各骨段网格内比例、左右对称、置信度；失败 `needs_manual_rig_review` 不写产物。体素权重代理多尺度重试并保持 0 未绑定/Top4/归一化。`pipeline.py` rig 缓存键加入 `rig-anatomical-fit-v1`，manifest/result 写贴合度摘要，失败不建版本/pointer/cache | `test_round9_anatomical_fit.py` 7 项：`textured_mesh`/`mannequin_static`/`white_mesh` 和 3 个不同比例/姿态参数人形全部真实绑定/形变通过；单椭球低置信度 Blender 拒绝且 API failed 仍仅 v0001/无 v0002/pointer；真实 API textured rig 发布 v0002、manifest 含 anatomical_fit、同参重跑 cache_hit 不重复版本；旧 180 项回归（含真实 Blender5.3.1/Godot4.8）通过 | **整改中/待复验** |
| R9-02（P1 新功能） | 骨骼仅 1px `SkeletonHelper` 细线，动画页强制关闭；绑定页无 rest 骨骼位置/长度编辑和后端版本化保存 | 新增 `bone_edit.py`、`bone_edit` job/API 与候选人工确认路由；`threeBoneOverlay.ts` 实体八面体骨段+球形关节、分色/X-ray/半透明/高亮/名称；`GlbViewer/RiggingView` 射线拾取拖动、轴约束/吸附/数值/父子同步/镜像/撤销重做/重置；保存重算/迁移权重 0 未绑定/Top4/归一化，并重跑全部动作形变/时长/Godot；只建候选不覆盖原 GLB/历史/current pointer；`was_bone_rest` 持久化末端长度；`AnimationView` 显式骨骼叠加开关 | `test_round9_bone_edit.py` 4 项（含真实 textured 临时副本 rig→bone_edit、原 SHA 不变、候选/人工确认、末端元数据往返）；`round9_bone_editor_ui.py` 真实 Chrome 通过：实体骨/关节、编辑、数值 +0.02、撤销/重做/重置、保存候选、刷新回看、动画叠加、1440×900/480×800/浅色、0 error；前端 typecheck/build 通过 | **整改中/待复验** |
| R9-03（S3） | 前端对任何未就绪 UniRig 硬编码“缺少权重”，覆盖后端真实 `home_missing`；模型服务页同样硬编码 | `SettingsView.vue` 新增统一 `reason_code` 映射并供工具环境页/模型服务页共用，显示后端真实 `reason`；仅 `weights_missing` 标为“缺少模型权重文件”，tooltip 解释其为可选 UniRig checkpoint，不等于动作库/GLB 蒙皮 weights；不自动安装/下载 | `tests/round9_settings_ui.py`：真实后端 3 个可选工具、UniRig/Kimodo 为 home_missing，两页均显示“未安装/未配置”；9 个 reason fixture 映射正确，只有 weights_missing fixture 显示缺权重；5.3.1/Godot 核心状态未受影响；`test_supervision_environment.py` 18/18 | **整改中/待复验** |
| R9-04（S3） | `.settings-body` flex 子项默认 `flex-shrink:1`，`.tool-table overflow:hidden` 把第三行 Kimodo 裁掉且不产生滚动高度 | `SettingsView.vue` 设置 `.settings-body > * { flex:0 0 auto }`、纵向滚动/明显滚动条槽、sticky footer 不遮末行、动态“共 3 项”，≤720px 工具行单列避免挤压重叠；保留键盘区域焦点 | `tests/round9_settings_ui.py` 真实 Chrome：1440×849/1024×768/820×768/480×800、浅色均 3 行可选工具无裁切/重叠，PageDown/滚轮滚动有效，配置按钮可用，浏览器错误 0；截图 `build/warfire_asset_studio_ui/round9_settings/` | **整改中/待复验** |
| R9-05（P1） | 默认入口仍是 `install_app.sh` 复制到 `~/Applications`，固定输出与文档未按“直接双击 .app”收口 | `build_app.sh release` 增加 `dist/` 同盘 staging、复制后复查 `package_verify`+严格 `codesign`、原子发布固定 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`；`.gitignore` 忽略 `dist/`；README/PACKAGING 默认直接双击与可选安装/升级/回滚分离，明确数据目录/只读 App/quarantine/公证边界 | `test_round9_portable_app_delivery.py` 4/4；最终 Release 重建 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、Tauri85.27MiB、dist92M、release `smoke`+dist 二次 `package_verify --smoke`/严格签名通过；可选安装后 `package_source_sync` 33/33（dist）+33/33（installed）；临时 Downloads 副本 `open -na` 后主/后端均来自临时 `.app`，`/api/health ok=true/version=1.0.0-p1/paid_cloud_enabled=false`，结束清理 found=0/residual=0。详见 `.development/TEST_RESULTS.md`、`docs/warfire_asset_studio/PACKAGING.md` | **整改中/待复验** |

### R9-02 视觉微调（骨骼显示略收细，整改中 / 待复验）

- 用户反馈实体骨骼略粗：`frontend/src/threeBoneOverlay.ts` 将骨段半径因子 `0.028→0.022`（约 -21.4%）、关节球半径因子 `0.039→0.031`（约 -20.5%），对应 clamp 同步收紧为骨段 `0.010–0.046`、关节 `0.014–0.060`；分色、X-ray、半透明、标签、拾取与编辑逻辑未改，仅调视觉体积。
- 验证：前端 `vue-tsc --noEmit` 与 Vite build（98 modules）通过；`round9_bone_editor_ui.py` 重新运行 **`ROUND9_BONE_EDITOR_UI_OK`**（新截图 `build/warfire_asset_studio_ui/round9_bone/01…07*.png`，0 浏览器 error）；`build_app.sh release` 重建并通过 `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、`WAS_RELOCATED_SMOKE_OK`、严格签名，dist 与可选 `~/Applications` 安装均已更新。状态仍为 R9-02 **整改中/待复验**。

### R9-02 交互易用性整改（整改中 / 待复验）

- **问题/需求**：用户反馈必须先选 X/Y/Z 才能调关节、长度不能直观从两端拖、旋转视角与编辑冲突；点击原生数字框上下微调箭头后参数会持续递增/递减；希望能按屏幕平面自由拖，空白处拖动转视角，转到侧面继续调前后深度，并可自动把关节吸附进网格内部。
- **修改**：`threeBoneOverlay.ts` 增加可见骨末端手柄（非末端骨的尾端复用子骨头球，选中/悬停时显示本骨尾柄并隐藏重合子球），`BonePickPart` 扩展 `tail`；`GlbViewer.vue` 在骨骼编辑态保持 OrbitControls，命中关节/骨段/末端时捕获并临时禁用相机，空白处左键拖动旋转、滚轮缩放；自由拖动改为相机屏幕平面，新增“贴合模型”开关（默认开），拖到模型上时通过鼠标射线取得前后表面交点并吸附到中间，离开轮廓时保持最后有效内部点，关闭后保留屏幕平面自由拖动；拖动期间 `bone-change(commit:false)` 实时更新右侧坐标/长度，松手单次提交历史。
- **数字微调失控修复**：新增 `components/BoneNumberField.vue`，骨骼坐标/长度/步长不再使用原生 `input[type=number]` spinner，而是 `type=text + inputmode=decimal` 与自定义一次点击只增减一步的 ▲/▼ 按钮；滚轮只滚动面板不改变数值；输入框失焦/回车才提交，无效输入回退显示；`boneRestFingerprint` 量化到 1e-5（与后端 `buildBoneEdits` 忽略阈值一致），避免 +step/-step 后浮点尾差误报 dirty。
- **真实浏览器验证**：`round9_bone_editor_ui.py` 通过 `ROUND9_BONE_EDITOR_UI_OK`：真实 CDP 鼠标拖 `forearm.R` 关节期间，面板坐标由 `[-0.49,1.38,0,-0.74,1.38,0]` 实时变为 `[-0.3808,1.3265,0.0107,…]`，单次撤销恢复全部原值；在模型空白处左键拖 60px 后选中骨屏幕投影移动 `13.21px`，证明相机确实旋转；自定义 ▲ 一次由 `-0.49→-0.48`，等待 0.9 秒不再继续变化，▼ 一次恢复 `-0.49`；原生 number 输入数 0、X/Y/Z 轴按钮数 0、`贴合模型` 默认勾选；1440×900/480×800/浅色与 0 浏览器 error 保持；前端 `vue-tsc --noEmit`、Vite build（101 modules）通过。最终 Release 已重建并更新 dist/可选 `~/Applications`，`WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、`WAS_RELOCATED_SMOKE_OK`、严格签名有效。状态仍为 **整改中/待复验**。

### R9 兼容与边界

- R8 修复未回退：`TOOLCHAIN_SIGNATURE` 保持 `...-r7`、`GODOT_ANIMATION_VERIFY_RULE_VERSION=godot-animation-coverage-v2`、显式 Blender 5.3.1 矩阵与 R8 21 项回归保持；R9-01 使用单独 `rig-anatomical-fit-v1` 进入 rig 缓存键，仅定向失效旧 rig 成功缓存，不改 R8 动作规则版本。
- 18 个标准骨、0 未绑定、Top4、归一化、逐片段真实形变/时长阈值均未降低；自动拟合报告是技术贴合度证据，不等于人工美术审核，`formal_gameplay_asset` 仍未放行。
- 自动权重/迁移对极端拓扑、服装遮挡与强烈非对称姿态仍可能失败并转人工；当前 R9 临时人形仅验证三种参数化比例/姿态，不替代正式复杂美术 GLB 验收。
- 用户原始 `textured_mesh.glb`/`white_mesh.glb` 只读；所有 API/Blender/Godot 测试使用临时 workspace 与临时 GLB 副本。未执行 git commit/push，未修改 `.supervision/`，未调用收费 API/上传/安装 TRELLIS.2。

## 第八轮监督整改记录（历史；第九轮监督复验确认 R8-01/R8-02/R8-05/R8-06 关闭）

| 监督编号 | 根因 | 修改内容与涉及文件 | 回归/实测 | 状态 |
|---|---|---|---|---|
| R8-01（S1） | `godot_verify.py` 把 `expected_action` 同时当作专项断言与覆盖过滤器；rig 复用只传首段，equip 只验 skin，actions 只验新增 id；manifest 却声明全部片段，错误版本被发布/激活/缓存 | `godot_verify.py` 以 Godot 实际加载的全部片段为唯一覆盖集合，与 glTF inspection 声明清单比对；缺失/重名/额外未声明/改名歧义阻断；`expected_action` 只保留专项断言，不再缩小检查；`GODOT_ANIMATION_VERIFY_RULE_VERSION=godot-animation-coverage-v2`，`rule_version/coverage_complete/checked_clips/declared_clips` 写入报告。`pipeline.py` 所有生成最终 GLB 的 rig/equip/actions/weight_edit/mesh_repair 路径统一传 `declared_actions` 与 `expected_durations`，`_godot_step` 复核逐片段证据与时长；`_manifest_matches_version` 对含动作产物要求规则版本/全覆盖/逐段通过/时长一致；`TOOLCHAIN_SIGNATURE` 升至 r7 | `test_round8_animation_gate.py` R8-01 6 项：only_bad/first_bad/last_bad/good_bad_good/explicit expected_action 全部拒绝；two_good 两段均有证据并通过；缺失/额外/重名声明阻断；真实 API 失败无 v0002/pointer/cache 且重试不命中；18 骨 mannequin `elbow_test` 好 + `attack` 坏拒绝。修复前 `Ran 10 tests in 91.688s FAILED (failures=21)`（含 R8-02）；修复后 R8 新测试总集 `Ran 21 tests in 173.117s OK` | **待复验** |
| R8-02（S1） | `deformation_exempt` 按 clip 名 (`root_/rigid_/wheel_/axle_/chariot_roll/root_only`) 直接跳过采样，`deform_required=false` 即通过 | `godot_verify.py` 删除名称豁免与 `rigid_or_root_motion_action_exempt`；所有片段真实 17 帧采样，依据实际骨骼/网格结果分类为 `skinned_deformation`、`pure_root_motion`、`rigid_articulated_motion` 或 `zero_motion`；`deform_required=false` 仅来自已验证的刚性节点运动，保留 `sampled_vertices/moved_non_root_bones/max_non_root_rotation_deg/pure_root_motion` 证据；`zero_motion` 任意名称均失败。`pipeline.py` 的缓存/发布使用同一结果 | `test_round8_animation_gate.py` R8-02：同一 all-root 数据改名 `bend/root_bend/rigid_bend/WHEEL_attack/axle_test/chariot_roll/root_only/rigid` 全部 `zero_motion` 拒绝；真实纯根运动普通名 `bend` 通过（sampled 4098、raw 0.11388m、pure_root_motion=true）；合法刚性轮轴 `wheel_roll` 以真实节点运动证据通过（sampled 4098、raw 0.60141m、max_deformation≈3.58e-7m、moved_non_root_bones 非空）；规则/工具链版本提升；旧 r6 坏 v0002 不命中（`test_old_r6_bad_rig_v0002_cache_is_never_reused_or_activated`） | **待复验** |
| R8-05（S1，Mac Blender 5.3.1） | `apply_actions.py` 新建动作时把所有骨骼改为 XYZ、把 scene fps 改为 12，导出全部动作前未恢复导入 quaternion Action 的模式/时基；`apply_equipment.py` 也重置骨骼为 XYZ；动作流水线只验新增 action_ids | `apply_actions.py`：捕获原始 fps/全部既有动作 frame_range 与时长；以统一导出 fps（当前 12）显式重采样既有动作 frame 坐标并保留秒时长；新建动作写入 QUATERNION F-curve；`stabilize_actions_for_export` 用 quaternion rest keys；`bake_socket_switches` 使用导出 fps；导出前 `validate_actions_before_export` 对每个动作校验无 Euler/AxisAngle 曲线、时长与保留基线一致、实际骨骼有运动，报告 `timebase_rescale/action_validation`。`apply_equipment.py` 在跟随检查与导出前保留/恢复导入旋转模式。`pipeline.py` 对 final_actions（新增+保留）逐段形变/时长/声明验收 | `test_round8_actions_preserve.py`：原始 `mannequin_rig.glb` + batch 新增 idle → `elbow_test` 仍 1.0s 且真实形变（显式重采样至 12fps 后 max_deformation 0.286036m；原 v0002 0.252751m），idle 1.0s/0.035610m，两段均检查；两个既有好片段 + idle 三段均 1.0s/通过；含坏保留片段的 batch 失败、无新版本/pointer/cache；旧 r6 坏 v0003 不复用并生成正确 v0004。修复前 `Ran 3 tests in 24.764s FAILED (failures=3)`、旧缓存测试在 r8 快照 `FAILED (failures=3)`；修复后全通过 | **待复验** |
| R8-06（S2） | `environment.py` 用 `>=4.3.0` 推断所有高版本可用，4.3.2/4.4/5.2/5.3.0/5.3.2/5.4 的 shim 均 ready/offline_ready | `environment.py` 新增显式 `BLENDER_VERIFIED_MATRIX=((5,3,1,"Darwin","arm64"),)`、`blender_version_supported()`、`require_verified_blender_runtime()`；`probe_environment` 仅登记矩阵内版本可运行真实能力探测，未验证版本 `blocked/unverified`、`version_supported=false`、`offline_ready=false`，原因明确“未完成兼容性复验，当前正式基线 Blender 5.3.1”；`pipeline.execute_job` 对 rig/equip/actions/weight_edit/mesh_repair/render/mount_compose/batch_item 在步骤/Blender/缓存前预检阻断。`docs/ENVIRONMENT.md` 登记支持矩阵与未来升级流程；未增加 4.3 渲染/动作名兼容分支 | `test_round8_environment.py` 5 项 + `test_supervision_environment` 更新政策：真实 5.3.1 ready；4.2.10/4.3.2/4.4/5.2/5.3.0/5.3.2/5.4 × shim 全部 blocked 且不运行能力探针；5.3.1 shim/真实能力探测通过；渲染/mount_compose 在未验证版本前 fail-fast 且不启动 Blender；未来注册矩阵 Positive/Negative；修复前环境定向 `FAILED (failures=2, errors=1)`，修复后 `Ran 10 tests in 3.886s OK` | **待复验** |
| R8-03 / R8-04（4.3.2 平台兼容） | 第三方 Linux/4.3.2 `BLENDER_EEVEE` 枚举失败；导入动作名变为 `elbow_test_ProbeSkeleton`；当前 Mac/5.3.1 不复现 | **仅保留审计记录**，按用户补充要求不开发 4.3.2 渲染/动作名兼容；由 R8-06 环境门禁阻断未验证版本 | 本机 5.3.1 真实渲染/骑乘/双车/轮轴/姿态回归通过；第三方 4.3.2 实机本机不可用 | **仅审计记录，不开发兼容** |

### R8 历史缓存、资产清单与边界

- `history_inventory.py`：SQLite `mode=ro&immutable=1` + `PRAGMA query_only=ON`，只读 manifest/GLB；真实旧 workspace 生成 `/tmp/was_r8_history_inventory.json`（1 资产 `textured_mesh`、3 版本、2 个派生版本 v0002/v0003 均 `recheck_required=true`，原因 `legacy_or_missing_animation_rule_version` + `animation_coverage_incomplete`；DB SHA-256 审计前后不变，未产生 WAL/SHM），清单见 `docs/warfire_asset_studio/ROUND8_HISTORY_RECHECK.md`；不删除/覆盖/自动修复历史版本。
- 新回归覆盖旧 r6 坏 rig v0002（R8-01 bad-late 与 R8-02 renamed stationary 两种输入）不命中、不激活、不新增版本且旧 artifact 不变；旧 r6 坏 action v0003 不命中，重新执行 correct pipeline 生成 v0004（`elbow_test`+`idle` 全检查）。
- 保留边界：未做收费 API/长时大批量压测；未实跑真实 Blender 4.3.2；历史已发布坏版本只输出只读复检清单；显式重采样旧动作至 12fps 已校验时长/形变（形变统计与原始 24fps 采样存在约 0.253→0.286m 差异，非零且通过阈值）；未改前端。
- **完整后端回归（开发自测，待监督独立复验）**：`Ran 180 tests in 490.653s — OK`（原 159 项全部保留，新增 R8 21 项；无 FAIL/ERROR/skipped；日志 `/tmp/was_r8_backend_full.log`）。复制监督探针到 `/tmp` 复跑 `r8_independent_probe.py`、`check8.py`、`r8_mannequin_*_probe.py`、`r8_environment_policy_probe.py` 均符合预期；用户 `textured_mesh.glb`/`white_mesh.glb` 真实 rig 仍 passed v0002，输出 SHA 与第七轮一致且原件 SHA 不变（`/tmp/was_r8_dev_user_outputs.log`）。

## 第七轮独立复验关闭、提交与构建记录（2026-12-27）

- **监督结论**：`.supervision/ROUND7_REPORT.md` / `HANDOFF_ROUND7.md` 确认 R6-01 独立复验通过并关闭、R5-01 一并关闭；原两个畸形变体与额外边界变体均检查失败/导入 400/无资产版本任务指针，159 项后端回归、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB、13/13 真实浏览器 UI、前端构建与源码同步均通过；本轮无新增未关闭问题。
- **本地提交**：`29f25cb57b415f098af7a38701678ff675f88b58`（`完成 Warfire Asset Studio 第五、六轮监督整改`），49 个文件（40 个修改 + 9 个新增），未包含 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物或负责人交接包文档改动；未 push。
- **提交后重建与安装**：`build_app.sh release` → `vue-tsc --noEmit && vite build` built in 1.01s、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid、Tauri 85.13 MiB / 磁盘 92M；`install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；安装副本 `package_verify --smoke` → `WAS_BUNDLE_VERIFY_OK` + `WAS_RELOCATED_SMOKE_OK`；`package_source_sync.py` → 工作树/Release/安装包后端 **30/30** 一致。
- **启动验证**：启动前确认无旧 WAS 后端/预览端口占用；新 App 进程 `/Users/wangchangdian/Applications/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio`（PID 69033）与内置后端（PID 69047，`127.0.0.1:59885`）运行，`GET /api/health` 返回 `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`；旧仓库 Release 路径无残留进程。

## 第六轮监督整改记录（R6-01 / R5-01 已由第七轮独立复验通过并关闭）

### R6-01（关联残余 R5-01，S1）多组 `JOINTS_n/WEIGHTS_n` 被静默忽略，畸形蒙皮仍自动通过并发布 `v0002`

- **监督问题编号**：R6-01（R5-01 残余）
- **根因**：第五轮 R5-01 整改将蒙皮解析限定为 `JOINTS_0/WEIGHTS_0`；`has_weight_attrs` 仅用前缀判断“存在蒙皮属性”，但额外 `JOINTS_n/WEIGHTS_n`（n≥1）没有参与成对、类型、数量、有限性、分量范围、跨组归一化、重复关节或绑定 skin 局部索引校验；`has_skin/rig_ok/invalid_joint_references/max_influences` 均由第 0 组推导，Godot 实际形变复核只读取导入后的 4 个影响，无法补偿源检查遗漏。
- **修改内容**：
  - `glb_inspect.py`：扫描每个 primitive 的全部 `JOINTS_n/WEIGHTS_n`；采用方案 A，对任意 n≥1 的额外组（无论数值是否合法、是否成对）显式报 `multiple_skin_influence_sets_unsupported`，错误定位 `mesh[i] primitive[j]`、属性名与适用时的 `vertex k`；同时校验额外组成对、`JOINTS_n` 为 VEC4 无符号整数且未 normalized、`WEIGHTS_n` 为 VEC4 FLOAT 或 normalized 无符号整数且未 normalized、两者数量与 POSITION 一致、权重有限且位于 0..1、跨所有组每顶点权重和按 1e-4 容差归一化、同一顶点非零权重不重复引用同一局部关节、并逐节点按绑定 skin 的局部关节范围校验所有组索引。报告新增 `influence_set_count`、`unsupported_influence_set_count`、`duplicate_joint_references`，`rig.rule_version` 提升为 `skin-binding-v3`；存在额外组或任一错误时 `has_skin=false`、`rig_ok=false`、`skinned_primitive_count=0`。
  - `pipeline.py`：`TOOLCHAIN_SIGNATURE` 由 `was-p2-blender53-godot48-r5` 提升为 `was-p2-blender53-godot48-r6`，定向失效旧派生缓存；源检查、绑定产物检查、缓存复用与发布前校验继续统一调用 `inspect_glb` 新规则，畸形多组蒙皮在源检查/导入前被拒绝，不能进入复用、缓存或发布。
  - `tests/test_round6_skin_sets.py`：新增 8 项回归，覆盖监督两个原反例、额外组不配对、权重类型/数量/未 normalized/NaN/Inf/负数/>1/跨组行和、关节类型/数量/有符号/ normalized、非零权重重复关节、数值上合法的多组仍按方案 A 拒绝、旧单组正例与缓存签名提升。
- **涉及文件**：`apps/warfire_asset_studio/backend/warfire_asset_studio/glb_inspect.py`、`apps/warfire_asset_studio/backend/warfire_asset_studio/pipeline.py`、`apps/warfire_asset_studio/backend/tests/test_round6_skin_sets.py`。
- **修复前失败（真实命令）**：`PYTHONPATH="$PWD/apps/warfire_asset_studio/backend" apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_round6_skin_sets -v` → 初始 5 项 R6 回归 `Ran 5 tests in 0.291s`、`FAILED (failures=12)`（两个原反例仍 `ok=true`，额外组畸形未被拒绝）；日志 `/tmp/was_r6_pre_fix.log`。
- **修复后通过（真实命令）**：同一命令 → `Ran 8 tests in 1.483s`、`OK`；日志 `/tmp/was_r6_post_fix_final.log`。
- **监督探针同源复跑**：将 `.supervision/evidence/round6/r6_extra_weight_set_probe2.py` 复制到 `/tmp` 并仅改 `BASE`/`OUT` 后执行（未改 `.supervision/`）→ `duplicate_weight_sum_2` 与 `invalid_joint_index_in_set_1` 均 `inspect.ok=false`、`has_skin=false`、导入 HTTP `400`、`unexpected_acceptance=false`；前者报 `跨组权重和 2.0 未归一化` 与重复关节；后者 `invalid_joint_references=4089` 并报 `JOINTS_1[0]=255 超出局部关节范围 0..1`；结果 `/tmp/was_r6_extra_weight_set_result_dev.json`、日志 `/tmp/was_r6_probe_dev.log`。
- **完整后端回归**：`PYTHONPATH="$PWD/apps/warfire_asset_studio/backend" apps/warfire_asset_studio/backend/.venv/bin/python -m unittest discover -s apps/warfire_asset_studio/backend/tests -v` → **`Ran 159 tests in 300.746s`、`OK`**（原 151 项全部保留 + 新增 R6 8 项；含真实 Blender 5.3.1 / Godot 4.8 绑定、形变、P5 组合正例与全部旧正例）；日志 `/tmp/was_r6_backend_full_final.log`。
- **UI 与交付包**：`round5_export_ui_regression.py` → `ROUND5_EXPORT_UI_OK` 13/13；`build_app.sh release` → `vue-tsc --noEmit && vite build`（1.67s）、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`；`install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED`；`package_source_sync.py` → `WAS_SOURCE_SYNC_OK files=30 release=30/30 installed=30/30`；`package_cleanup.py --all --verify-none` → `found=0 terminated=0 residual=0 verify=ok`。
- **兼容性**：未改变任何既有阈值（0 未绑定顶点、权重和容差 1e-4、UV、形变、循环语义均保持）；单组 `rig_control/static_control/blender_rig.glb/mannequin_rig.glb` 与用户 `textured_mesh.glb`/`white_mesh.glb` 正例在完整回归中继续通过，原夹具与用户 GLB 均只读并在测试后校验 SHA 不变；`TOOLCHAIN_SIGNATURE` 由 r5 升至 r6，使旧 r5 派生缓存不能继续命中。
- **未验证/残余风险**：方案 A 只支持第 0 组 4 个影响，数值合法的多组蒙皮也被显式拒绝（需完整支持时应另立方案 B 并打通 Godot/Blender 实际影响采样）；未对旧工作区中历史已发布的坏版本做自动追溯清理；真实 4.3.2 Blender 跨版本实机、正式复杂美术与付费 Provider 不在本轮范围。
- **复验与关闭状态**：**独立复验通过 / 关闭**（监督方第七轮基于最新冻结快照独立复验；证据 `.supervision/ROUND7_REPORT.md`、`HANDOFF_ROUND7.md`）。R6-01 与 R5-01 均已关闭；实际整改提交 `29f25cb57b415f098af7a38701678ff675f88b58`，提交后构建/安装/源码同步与启动验证见上节。

## 第五轮监督整改记录（2026-12-26 开发自测历史；除 R5-01 外监督方第六轮已确认通过）

> 以下为第五轮当轮开发方实现与自测历史记录，不自行关闭监督问题。监督方第六轮独立复验（`.supervision/ROUND6_ISSUES.md`）确认 R5-02～R5-08、R5-10、R5-11 与 R4-01～R4-05 通过，R5-09 本机路径通过/真实 4.3.2 跨版本未实机；R5-01 因残余 R6-01 仍未关闭。第五轮未 commit / push，未修改 `.supervision/`、原始 GLB、收费 API 或外部 Provider。

| 监督编号 | 根因 | 修改内容与涉及文件 | 主要回归/实测 | 状态 |
|---|---|---|---|---|
| R5-01 | 蒙皮校验全局合并所有 skin 关节，未验证节点实际绑定、成对属性/负权重/行和，weights_absent/negative 误通过；残余多组影响集见 R6-01 | `glb_inspect.py` 逐节点→mesh→primitive→局部 skin 校验，JOINTS/WEIGHTS 成对、VEC4/类型/数量/有限/0..1/归一化/索引，定位节点/图元/顶点；支持多个独立 skin 组合但禁止未绑定/共享混合；`pipeline.py` 缓存/复用同规则并提升 TOOLCHAIN；R6-01 补齐多组校验/拒绝 | `test_round5_integrity.Round5SkinAndUvTests`：weights_absent、negative_weights（-0.25/1.25）、skin_detached、second_skin_cross_reference 全部检查器拒绝；导入 API 400 且不建版本；blender_rig/mannequin_rig/static 正例通过；P5 真实多 skin 组合回归通过；第七轮独立复验确认残余 R6-01 已闭合并保持正例通过 | 独立复验通过 / 关闭（第七轮） |
| R5-02 | 只查 AnimationPlayer/骨骼角度，全权重 root 时网格不动仍发布 | `godot_verify.py` 用真实 Godot 读取 ARRAY_VERTEX/BONES/WEIGHTS + Skin bind/Skeleton pose，CPU 蒙皮采样 17 帧；比较刚性不变量（成对距离）区分真实形变、纯根运动、命名刚性动作；失败包含动作名/最大形变/原始位移证据；`pipeline.py` 产物复用同规则 | `test_round5_integrity.Round5DeformationGateTests`：blender_rig 最大形变>0.01m通过；all_root 0m/0移动被拒且真实 rig job failed、只留 v0001、无 current.json；中点回静置正例通过；纯根运动与 wheel_roll 刚性正例不误拒 | 待复验 |
| R5-03 | 仅检查存在 TEXCOORD_0，未解析材质→textureInfo→texCoord/transform→UV accessor | `glb_inspect.py` 对 primitive 实际材质（含 variants）解析纹理/texCoord（KHR_texture_transform 覆盖），校验所需 TEXCOORD_n 存在、VEC2/VEC3、类型、数量、有限值；`pipeline.py` compact inspection 保存 `uv`，所有绑定/修复/减面/导出产物共享检查 | `test_round5_integrity`：uv_missing、uv_wrong_set、rig_uv_missing、transform texCoord=1 全拒绝并定位 material/primitive/UV 集；textured_mesh/blender_rig 正例通过；旧 100 回归保留 | 待复验 |
| R5-04 | 前端硬编码 `loop=!static`，attack/draw_weapon 被循环，9帧未含0.75s末帧；后端无 effective profile | `pipeline.py:resolve_render_action_profile` + `_execute_render_pipeline`；`api.py:RenderCreateBody.loop=None/create_render`；`ExportView.vue` 继承 action profile，未知显式选择 | `test_round5_render` 17/17：attack loop=true 400、默认/false 为 fps12/duration0.75/10帧，idle/walk true为12帧，未知缺 loop 409、显式 false/true生效；真实浏览器 UI 回归见 TEST_RESULTS | 待复验 |
| R5-05 | mask 原始值未与 atlas 合取，关闭图集仍摘要/请求遮罩且空选择可点 | `ExportView.vue` `effectiveOutputs.mask=atlas&&mask`，watcher 清 mask，按钮/摘要/请求/预览/下载/toast 共用有效输出与实际文件清单 | `round5_export_ui_regression.py` 真实 Chrome：GLB-only 0 `/renders`只下载GLB；atlas-only不提示mask；空选择disabled；网络/下载/文案一致 | 待复验 |
| R5-06 | job 完成后丢 response.render.id、刷新失败沿用 activeRender，旧128px被当新256px成功导出 | `ExportView.vue` 保存 render/job/请求快照；按 ID 获取并校验 asset/version/action/job/frame_size/fps/frame_count/loop/manifest hash；刷新/详情失败抛错并清 active，无旧下载/成功toast；文件下载校验 SHA；`db.py` 列表确定性排序 | `round5_export_ui_regression.py` 阻断列表刷新：B render passed但刷新失败，无旧 A file 请求、无成功 toast、错误可重试；正常与缓存命中下载 SHA/尺寸一致 | 待复验 |
| R5-07 | UI 固定“Godot 配置已接通”，实际只下载3散件 | 本轮明确采用方案②：`ExportView.vue` 移除/禁用完整包/验收配置文案，显示仅GLB/图集/遮罩散件及不包含sh清单；同步应用说明 | `round5_export_ui_regression.py` DOM/下载清单一致，不含虚假完整包；真实下载仅散件；旧 GLB/atlas 功能回归通过 | 待复验 |
| R5-08 + R4-03 | 缓存命中共享物理目录，编辑B污染A；MaskEdit未校验action；时间轴DB CAS/回滚/交换/journal/逐帧hash不足 | `pipeline.py` `_materialize_render_cache_hit` 写时复制B专属目录并改写manifest/report render_id/source_manifest/hash，校验缓存身份；`api.py` MaskEdit action/version/归属先验，render文件hash，时间轴统一锁+CAS+安全回滚，`_swap_render_dir` journal/恢复；`rendering.py` 全量逐帧路径/sha/bytes/PNG尺寸；`render_events.py` 统一锁；`godot_sprite_verify.py` 报告身份/hash | `test_round5_render` 17/17（缓存独立B、遗留别名COW不改A、错action/版本拒绝、并发PUT CAS、失败回滚不覆盖成功、交换各阶段恢复、逐帧篡改拒绝）；`test_round3_core` 10/10 | 待复验 |
| R5-10 | Bone Heat 对249分离壳体A-pose人形失败，模板T-pose骨链不适配 | `bind_template.py` 保留/修通 A-pose手臂方向估计与模板长度拟合，直接失败时体素代理求权重→Data Transfer回原网格→Top4归一化；输入SHA校验、防覆盖、临时输出与失败清理；`pipeline.py` 真实绑定产物按新蒙皮/UV/形变规则复检 | `/Users/wangchangdian/Downloads/textured_mesh.glb` 临时副本：24,696顶点全绑定、0未绑定、Top4、最大和误差4.84e-08、右肘位移0.48788m、重导入1955顶点>1mm、Godot角度64.99999°且形变门禁通过、真实API发布v0002；原SHA=31ba67…8efe8不变；旧mannequin/blender_rig正例通过 | 待复验 |
| R5-11 | materials=0 合法 glTF 默认材质被法线/材质门禁当硬失败，拓扑警告描述不足 | `glb_inspect.py` 拆开 normals/材质引用：默认/常量材质无需UV，保留纹理UV门禁；mesh_integrity warn可见3边界/3退化；`pipeline.py` compact保存materials/uv | 用户 `white_mesh.glb` SHA=22699f…af1291只读，检查ok带3边界+3退化warn，不再400并可导入分配v0001；有材质/贴图正例及R5-03反例保持 | 待复验 |
| R5-09 | Blender旧Action无slots导致绑定崩溃；环境仅--version即ready | `bind_template.py` `getattr(action,"slots",())`兼容旧/新；`environment.py` Blender最低4.3+真实能力探测，不满足blocked；`test_supervision_environment.py` 分支覆盖 | 本机5.3.1真实绑定/动作/装备/骑乘正例通过；模拟无slots旧Action回退通过；<4.3/缺能力fixture blocked；Linux4.3.2顾问日志与源码路径已记录，真实4.3二进制本机未安装未实测 | 待复验 |
| R4-01 | 首次渲染未写events SHA；缓存只查存在/整值，合法events与失败Godot报告仍命中；cache key缺模板/音效 | `pipeline.py` `_render_cache_dependencies`、首次写events SHA与dependency hash；validator绑定manifest/report render_id、events hash/payload、Godot报告ok/errors/result/source_manifest/hash、全帧/图集/sounds/files；RENDER_ALGORITHM v3，模板/音效依赖入键；`godot_sprite_verify.py` 报告含身份/hash | `test_round3_core` 10/10 + `test_round5_render` 17/17（合法events篡改、失败报告篡改、模板/音效变更拒绝；外部render_id拒绝；正常缓存命中仍可用）；真实P3回归最终记录见TEST_RESULTS | 待复验 |
| R4-02 | staging前即停旧服务；.previous轮换/SIGKILL无恢复 | `install_app.sh` cleanup推迟到staging全部通过后；journal+fsync+同级临时名恢复/轮换；`installer_round5.py` 19故障注入 | 19/19 PASS：ditto/codesign/verify失败cleanup_calls=0旧服务连续；成功只停1次；SIGKILL各阶段恢复；旧 `package_install_rollback.py` 7/7保持 | 待复验 |
| R4-04 | db.activate_version接受aborted/无CAS；无outbox中断可自动发布；P5选最佳轮轴/pose只>2°/job无profile快照/失败两事务 | `db.py` outbox状态门禁+expected_latest CAS；`pipeline.py` 仅pointer_written恢复，无outbox publishing隔离；`mounts.py` profile hash快照、全滚动动作/轮轴side/方向/比例/同步实值、pose精确采样、atomic fail/recover；`compose_mount.py`/`godot_mount_verify.py` 双向约束 | `test_round5_publish` 3/3（aborted/非pointer_written拒绝、CAS、无outbox恢复隔离）；`test_round5_mounts` 8/8真实Blender/Godot；多skin真实P5组合回归通过；旧Round2/3 outbox回归通过 | 待复验 |
| R4-05 | Generation吞错/无patch序号；Batch/Animation await后仍写；Rigging失活留全局快捷键 | `GenerationView.vue` loadGroups返回bool失败阻断成功，patch每group序号与selected回滚；`BatchView.vue` await后active守卫；`AnimationView.vue` mounted/active/epoch守卫；`RiggingView.vue` onActivated/onDeactivated配对 | 新增 `round5_lifecycle_ui_regression.py` 真实 Chrome 慢响应/失败注入/多标签；最终真实结果记录见 TEST_RESULTS | 待复验 |
| R4-06（本轮仅内部安全） | SPDX表达式内嵌NOASSERTION可绕过，npm/Cargo metadata缺证据，主机路径/失效shebang | `package_payload.py`/`package_verify.py` token级SPDX校验、Python/npm/Cargo metadata证据、清理console scripts/direct_url/sboms并扫描主机路径；`package_sbom_licenses.py`扩展；对外分发/公证/正式许可法律审查按任务明确暂缓 | `package_sbom_licenses.py` 46 checks PASS；临时副本真实finalize/verify 2400 files、514 packages、主机路径0、runtime import通过；最终包已重建并复核：`files=2400/macho=98/sbom=514/bytes=90274433`、严格签名/搬迁启动/主机路径0、源码30/30同步 | 待复验 |

## WAS-001 · 派生缓存跨父版本碰撞

- 原因：缓存键仅使用继承自原始导入的 `source_sha256`，不同绑定父版本共享同一哈希；缓存命中未校验产物文件和 manifest 父版本。
- 修改内容：派生缓存键加入实际父 GLB 内容哈希、请求父版本、工具链签名，以及模板/装备/挂点/动作定义/算法指纹；缓存命中校验 GLB 存在、manifest 哈希、父版本、cache_key 与依赖输入哈希；缓存损坏时不再复用并生成新版本。
- 涉及文件：`apps/warfire_asset_studio/backend/warfire_asset_studio/pipeline.py`、`db.py`、`backend/tests/test_supervision_remediation.py`。
- 测试命令：`python .supervision/tests/adversarial_backend.py --repo <repo>`；`PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_supervision_remediation.PublishRecoveryTests.test_cache_hit_validates_file_hash_and_rebuilds_when_corrupted -v`。
- 测试结果：监督对抗脚本三项全 PASS（异父装备/动作均新版本且 manifest parent 正确）；文件损坏缓存回归 PASS；后端全量回归中相关端到端及 P1 缓存命中 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-002 · 批量装备局部覆盖/清空错误

- 原因：预检只返回请求覆盖项，执行时又传请求项，Blender 先清空全部 `WAS_Equip_*`，导致未指定旧装备丢失；显式 `null` 被合并且无 `remove` 操作。
- 修改内容：预检返回完整 `merged_equipment`，显式 `null` 生成 `remove` 并视为变更；执行传入完整合并清单与 `allow_empty`；Blender 允许清空后导出空装备，保留未指定槽位（按完整清单重建）。
- 涉及文件：`backend/warfire_asset_studio/batch.py`、`pipeline.py`、`backend/warfire_asset_studio/blender_scripts/apply_equipment.py`。
- 测试命令：`python .supervision/tests/adversarial_equipment_merge.py --repo <repo>`；`python .supervision/tests/adversarial_backend.py --repo <repo>`。
- 测试结果：局部替换后为 `[bronze_shield, roman_sword]` PASS；显式清空 `hand.L` 预检为 ready + remove PASS；装备缓存父版本测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-003 · 顶栏保存假成功

- 原因：`App.vue` 顶栏保存只派发事件并 toast，未调用 API 却声称已持久化 SQLite。
- 修改内容：顶栏保存/撤销/重做禁用并明确当前页面无统一保存入口；`Ctrl/Cmd+S` 不再伪造持久化；页面内真实保存入口（时间轴、设置、遮罩编辑等）保留并有成功响应后提示。
- 涉及文件：`frontend/src/App.vue`、相关页面文案、`tests/frontend_remediation_ui.py`。
- 测试命令：`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：真实浏览器断言保存按钮禁用、无“已持久化”文案、`Ctrl+S` 同步发起的 fetch 增量为 0；测试通过。
- 待复验状态：**待监督独立复验**。

## WAS-004 · 取消排队批量子任务后行/快照仍 queued

- 原因：取消 API 只更新 `jobs`，批量 row、snapshot state/counts 未同步；后续 execute 被 `batch_running` 阻塞。
- 修改内容：新增单事务 `cancel_job_transaction`，queued batch job 的 job/row/snapshot/counts 原子同步；取消行在显式重新执行时重检；运行中任务仍在阶段边界响应取消。JobRunner 取消也写 row=cancelled。
- 涉及文件：`backend/warfire_asset_studio/db.py`、`api.py`、`pipeline.py`、`batch.py`。
- 测试命令：`python .supervision/tests/adversarial_state_machine.py --repo <repo>`；`test_supervision_remediation.BackendIntegrationRemediationTests.test_cancel_atomic_put_explicit_version_and_corrupt_manifest -v`。
- 测试结果：queued 取消后 row/snapshot=cancelled、execution_counts.cancelled=1、二次 execute 返回 200；测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-005 · 批量多行更新非事务

- 原因：`update_snapshot` 逐行调用多条连接，后续行 404/校验失败时前面行已写入而 revision 未递增。
- 修改内容：先全量校验选项、所有目标行、锁定状态与有效配置；再用 `update_batch_atomic` 单 SQLite `BEGIN IMMEDIATE` 事务写全部行/选项/revision+1/preview 清理，任何失败回滚。
- 涉及文件：`backend/warfire_asset_studio/batch.py`、`db.py`。
- 测试命令：`python .supervision/tests/adversarial_state_machine.py --repo <repo>`；`test_supervision_remediation...test_cancel_atomic_put_explicit_version_and_corrupt_manifest -v`。
- 测试结果：正常行+缺失行 PUT 返回 404，revision 保持 1，首行 overrides 保持 `{}`；测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-006 · 显式不存在 source_version 静默回退 v0001

- 原因：`_source_asset` 查询不到显式版本后继续走默认源版本。
- 修改内容：只要任务参数显式给出非空 `source_version`，必须精确属于该资产且存在；缺失立即失败；未提供时才选择默认导入版本。
- 涉及文件：`backend/warfire_asset_studio/pipeline.py`。
- 测试命令：`python .supervision/tests/adversarial_state_machine.py --repo <repo>`；`test_supervision_remediation...test_cancel_atomic_put_explicit_version_and_corrupt_manifest -v`。
- 测试结果：`inspect` 指定 `v9999` 任务失败且无 resolved version；测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-007 · 损坏 manifest 被吞为未绑骨并安排自动绑定

- 原因：`batch._read_manifest` 捕获 JSON 异常后返回空 dict，预检误判无骨架并计划 auto_bind。
- 修改内容：`_read_manifest` 校验 GLB 存在/哈希、manifest JSON/对象/版本/GLB 哈希/检查报告；缺失/损坏/哈希不符返回 `manifest_corrupt`，预检优先阻断且不产生自动绑定操作。
- 涉及文件：`backend/warfire_asset_studio/batch.py`。
- 测试命令：`python .supervision/tests/adversarial_state_machine.py --repo <repo>`；`test_supervision_remediation...test_cancel_atomic_put_explicit_version_and_corrupt_manifest -v`。
- 测试结果：损坏报告资产预检 blocked / `reason_code=manifest_corrupt`，无 auto_bind；测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-008 · 畸形 GLB 导致导入 API 500

- 原因：检查器对 images/accessor/bufferView 等索引未做边界/类型校验，异常逃逸到 FastAPI。
- 修改内容：GLB 头/块/JSON 顶层/数值/容器/索引/offset/length/stride 全面结构化校验；`inspect_glb` 顶层兜底返回结构化失败报告；导入层将检查异常包装为 `ImportRejected` 并返回受控 4xx + 中文原因/报告。
- 涉及文件：`backend/warfire_asset_studio/glb_inspect.py`、`importer.py`、`backend/tests/test_supervision_glb.py`。
- 测试命令：`python -m unittest tests.test_supervision_glb`（见后端口径）；`python .supervision/tests/adversarial_state_machine.py --repo <repo>`。
- 测试结果：畸形 `images[0].bufferView=99` 等 9 项回归 PASS；导入 API 返回 HTTP 400 与结构化 `inspection.ok=false`；PASS。
- 待复验状态：**待监督独立复验**。

## WAS-009 · GLB 检查器忽略 scene node 世界变换

- 原因：bounds/ground_y 直接使用局部 POSITION，根缩放/层级 TRS/矩阵不参与。
- 修改内容：计算 scene 节点局部 TRS/列主序矩阵并累乘 parent world；对 mesh 实例顶点应用世界矩阵后计算 bounds/height/ground_y；补嵌套非均匀缩放、矩阵、根缩放 0.5 回归。
- 涉及文件：`backend/warfire_asset_studio/glb_inspect.py`、`backend/tests/test_supervision_glb.py`。
- 测试命令：`python .supervision/tests/adversarial_state_machine.py --repo <repo>`；`test_supervision_glb.py`。
- 测试结果：根缩放 0.5 高度比精确 0.5（1.734803→0.867402）；嵌套/矩阵回归 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-010 · 页面假按钮/误导文案

- 原因：AnimationView 应用动作、ExportView 预览图集、InspectView 定位/居中、SettingsView 工具配置等控件仅 toast 或无可执行效果。
- 修改内容：未实现控件统一 disabled 并写明原因/替代入口；Export 参数中后端未消费项固定为规范且禁用，保留真实图集渲染/预览；Inspect 改为只读单视图；Settings 仅保留真实重新检测/设置保存；清理 P2 接入等矛盾文案。
- 涉及文件：`frontend/src/views/{AnimationView,ExportView,InspectView,SettingsView,RiggingView}.vue`、`tests/frontend_remediation_ui.py`。
- 测试命令：`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`；`python apps/warfire_asset_studio/tests/ui_smoke.py`。
- 测试结果：浏览器逐页断言假按钮 disabled、真实图集预览按钮可用、误导文案清除；两项 UI 测试 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-011 · 多标签状态与后台停绘

- 原因：切换标签卸载状态，后台 rAF/音频/监听持续运行；glbUrl 切换未释放过期资源。
- 修改内容：KeepAlive + 资产路线/上下文标签/滚动记忆；GlbViewer 同时受 deactivated、IntersectionObserver、document.hidden 控制 rAF；切换 URL 时引用计数 blob URL 与过期 GLTF 资源释放；AnimationView 隐藏/停用暂停音频并移除监听；Tasks/Batch/Generation 轮询与监听随生命周期停止；增加只读生命周期计数供自动化断言。
- 涉及文件：`frontend/src/{App.vue,lifecycle.ts,store.ts,api.ts,components/GlbViewer.vue}`、相关视图、`tests/frontend_remediation_ui.py`。
- 测试命令：`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：44 次启动/44 次停止、音频 1/1、最终 activeRenderLoops=0/activeAudio=0；deactivated/document.hidden/IntersectionObserver/URL 租约释放/时间轴恢复均 PASS；未做 5 标签 ×20 次内存/GPU 定量承诺。
- 待复验状态：**待监督独立复验**。

## WAS-012 · 浅色主题硬编码与 480 窄窗

- 原因：多处深色硬编码表面；Tauri `minWidth` 为 1120，窄屏直接隐藏侧栏。
- 修改内容：新增语义表面变量并替换硬编码深色背景；`minWidth=480/minHeight=640`；720px 以下导航为带遮罩抽屉，480px 下页面单列/堆叠且无横向溢出；浅色关键卡片/查看器/任务面板断言非深色。
- 涉及文件：`frontend/src/styles/main.css`、各视图样式、`src-tauri/tauri.conf.json`、`tests/frontend_remediation_ui.py`。
- 测试命令：`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`；`python apps/warfire_asset_studio/tests/ui_smoke.py`。
- 测试结果：480px 13 条路由全部检查、抽屉可用、无横向溢出；浅色截图已生成；既有 1280/1440/1920 回归 PASS。
- 待复验状态：**待监督独立复验**。

## WAS-013 · 发布目录先暴露后写 DB 导致孤儿版本

- 原因：`rename` 后写 DB，DB 失败留下 `v0002` 并阻断重试。
- 修改内容：单调持久化版本分配；先写 `publishing` 行（candidate 同理）再写 final 目录；激活/发布指针可重试；启动处理器隔离未引用孤儿目录并恢复可验证 publishing 行；DB 分配失败消耗版本号但不暴露目录；重复发布复用幂等候选/发布行。
- 涉及文件：`backend/warfire_asset_studio/pipeline.py`、`db.py`、`tests/test_supervision_remediation.py`。
- 测试命令：`python .supervision/tests/adversarial_publish_recovery.py --repo <repo>`；`test_supervision_remediation.PublishRecoveryTests`。
- 测试结果：add_version 失败后无孤儿目录、重试成功且无冲突；rename 后 DB 失败留下可恢复 publishing，重试幂等恢复为 published，仅 1 个派生版本；PASS。
- 待复验状态：**待监督独立复验**。

## WAS-014 · 首件预览实际发布正式版本并更新 latest

- 原因：preview 走普通发布路径，创建 `published` 并改 `latest_version`。
- 修改内容：预览阶段写 `candidate` 状态与目录，不更新 latest/published 指针；正式 execute 命中候选后激活为 published 并复用同版本，不重跑/不增重复版本；前端批量结果语义与官方测试同步更新。
- 涉及文件：`backend/warfire_asset_studio/pipeline.py`、`db.py`、`batch.py`、`frontend/src/views/BatchView.vue`、`backend/tests/test_p2_batch.py`。
- 测试命令：`P2RealPipelineTests.test_full_batch_preview_cache_and_height_independent_actions -v`。
- 测试结果：预览后 latest 仍为 v0001、三个派生版本 state=candidate；正式执行后 latest 指向候选动作版本、版本数不变且 cache_hit=true；PASS。
- 待复验状态：**待监督独立复验**。

## WAS-015 · 无版本提升/回滚入口与审计

- 原因：版本只追加，无受控切换 latest/published 的 API 和管理入口。
- 修改内容：新增 `POST /api/assets/{asset_id}/versions/{version}/promote` 与 `/rollback`，校验不可变文件/哈希/manifest，只切换指针并写 `version_audit_events` 与 `published/current.json`；前端资产库预览增加“版本管理与回滚”弹窗及明确二次确认，候选不可直接发布。
- 涉及文件：`backend/warfire_asset_studio/api.py`、`pipeline.py`、`db.py`、`frontend/src/views/LibraryView.vue`、`types.ts`、`tests/test_supervision_remediation.py`、`tests/frontend_remediation_ui.py`。
- 测试命令：`test_supervision_remediation.BackendIntegrationRemediationTests.test_rollback_and_promote_existing_immutable_versions_with_audit -v`；`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：rollback v0002→promote v0003→rollback v0001 均成功、历史文件哈希不变、审计事件顺序正确；浏览器确认弹窗回滚真实切换后端 latest 且关闭弹窗；PASS。
- 待复验状态：**待监督独立复验**。

## WAS-016 · `/api/health` 文档与鉴权不一致

- 原因：README 称 health 免鉴权，实际挂在全局 Bearer router。
- 修改内容：将 `/api/health` 移到 app 公开路由，仅返回 `ok/name/version/paid_cloud_enabled`；其他 `/api/*` 保持 Bearer；README/ENVIRONMENT 同步。
- 涉及文件：`backend/warfire_asset_studio/api.py`、`README.md`、`docs/ENVIRONMENT.md`。
- 测试命令：`python .supervision/tests/security_probe.py --repo <repo>`；`test_supervision_remediation.BackendIntegrationRemediationTests.test_health_is_public_and_websocket_requires_one_time_ticket -v`。
- 测试结果：无 Bearer `/api/health` 200、`/api/assets` 401；PASS。
- 待复验状态：**待监督独立复验**。

## WAS-017 · 会话令牌暴露面与构建卫生

- 原因：sidecar 以 CLI 参数传 token、`/dev/urandom` 失败降级低熵、WebSocket 长期 token 放 query、构建可能继承 `VITE_WAS_*`。
- 修改内容：token 通过 `WAS_API_TOKEN` 环境变量传入；`/dev/urandom` 读取失败拒绝启动；后端 `--token` 移除；WebSocket 改为 Bearer 获取 30 秒一次性 ticket；sidecar 不再广播/记录 token；构建脚本 unset `VITE_WAS_TOKEN/VITE_WAS_API_URL` 并检查生产 bundle 无 `was-dev-token`；前端 `buildWebSocketUrl` 先换票。
- 涉及文件：`src-tauri/src/sidecar.rs`、`backend/warfire_asset_studio/{__main__.py,api.py}`、`scripts/{build_app.sh,run_backend.sh}`、`frontend/src/api.ts`、`tests/frontend_remediation_ui.py`。
- 测试命令：`python .supervision/tests/security_probe.py --repo <repo>`；`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`；`cargo test --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml`。
- 测试结果：安全探针全 PASS；浏览器观测 WS URL 仅含 `ticket=` 且连接成功、无 `token=`；生产 dist 无 `was-dev-token`；Cargo 单测见 TEST_RESULTS。
- 待复验状态：**待监督独立复验**。

## WAS-018 · 模板第二事实源与可选工具误报 ready

- 原因：DB seed 使用代码常量，执行器读 JSON；UniRig/Kimodo 目录存在即 ready。
- 修改内容：模板加载器统一校验 schema（重复键/ID/未知引用/骨骼循环/有限数值等）并计算规范化 SHA-256；DB seed 读取同一 `resources/templates.json`、记录 meta `template_sha256`、清理陈旧内置库项；可选工具需 `was-tool.json`/环境 manifest 校验版本、可执行权限、非空权重和许可证，缺失返回 blocked+fallback。
- 涉及文件：`backend/warfire_asset_studio/{templates.py,db.py,environment.py}`、`src-tauri/tauri.conf.json`、`backend/tests/test_supervision_environment.py`。
- 测试命令：`python -m unittest test_supervision_environment -v`；`test_supervision_remediation.BackendIntegrationRemediationTests.test_library_seed_uses_validated_template_bundle_hash -v`。
- 测试结果：环境/模板 13 项 + DB seed 哈希测试 PASS；空目录/无执行权限/空权重/缺许可均 blocked；模板漂移/循环/未知引用被拒绝。
- 待复验状态：**待监督独立复验**。

## 监督关闭规则提醒

- 以上条目均为开发方自测记录；**不得由开发方标记 CLOSED**。
- 复验时请以 `.supervision/` 规则为准；若监督对抗脚本存在证据口径问题（例如“重试成功后 v0002 是否仍算孤儿”），以当前 `tests/test_supervision_remediation.py` 的数据库/目录对照证据补充判断，不弱化验收。

## 内部追加修复（ARK-LIVE-001，非监督编号）

- 原因：按补充的 Hyper3D Gen2 协议复核时发现，`ark_hyper3d` 配置错误允许 0 张图片（文本生 3D，违反仅参考图生成静态 GLB 的付费边界）；`ArkHyper3DTransport` 缺少结果下载实现，真实任务完成后会在下载路径失败；状态查询还直接信任持久化 locator，存在把 Bearer 发送到非 Ark 域名的风险。
- 修改内容：Ark 最少参考图改为 1 张并移除 `text_to_static_glb`；预览/构建统一返回 `image_required`。提交体保持 `model + content(text + image_url[])` 协议；新增公网 HTTPS 参考图 URL 入口与本地副本（`source_url`，schema v8），live 请求优先使用原始 HTTPS `image_url`，本地上传才回退 `data:` URL；查询 URL 始终由配置的 HTTPS Ark API 源和 `remote_id` 重建；新增 HTTPS 公网地址校验、无 Authorization 转发、流式大小限制、临时文件原子替换和 SHA-256 结果下载。UI 明确显示“仅参考图 → 静态 GLB”与上传格式待实测状态。
- 涉及文件：`apps/warfire_asset_studio/resources/generation_providers.json`、`backend/warfire_asset_studio/generation_contract.py`、`generation.py`、`backend/tests/test_p4_generation.py`、`frontend/src/views/GenerationView.vue`、`README.md`、`docs/warfire_asset_studio/PROGRESS.md`。
- 测试命令：`PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python -m unittest apps.warfire_asset_studio.backend.tests.test_p4_generation -v`。
- 测试结果：P4 6/6 PASS；使用 fake httpx 客户端验证提交请求体、HTTPS 参考图 URL 安全下载与 live 原始 URL 优先、Bearer 只发往 Ark API、查询 URL 不使用恶意 locator、结果下载不带 Authorization、SSRF/大小校验、提示词/图片顺序与纯文字拒绝；**未发起真实网络/计费请求**。
- 待复验状态：开发自测通过；真实 Ark 单件与 `data:` 图片上传兼容性仍待用户在明确授权后验收，监督问题仍待独立复验。


## 内部追加迭代（COMPARE-001，非监督编号）

- 原因：WAS-036 仍缺真实世界比例对齐，Compare 页“统一比例/镜头”只有手动绝对距离，默认自动适应会把不同尺寸模型按各自包围盒缩放。
- 修改内容：`GlbViewer` 新增 `alignFeet`（目标点移至模型最低点、fit 半径计入脚底偏移）并暴露只读 `data-camera-distance/data-align-feet`；Compare 使用版本 bounds 高度显示 A/B 实际高度，新增“真实世界比例”开关，开启后两窗共用按最大高度计算的镜头距离，关闭后各自自动适应；不写回源 GLB。
- 涉及文件：`frontend/src/components/GlbViewer.vue`、`frontend/src/views/CompareView.vue`、`tests/ui_smoke.py`。
- 测试命令：`npm --prefix apps/warfire_asset_studio/frontend run typecheck`；`python apps/warfire_asset_studio/tests/ui_smoke.py`；`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：typecheck、`UI_SMOKE_OK`、`FRONTEND_REMEDIATION_UI_OK` 均通过；真实浏览器断言两窗 `data-align-feet=true`，开启真实比例后两窗 `camera-distance` 相等且 >0.5，高度摘要含米制 A/B；浏览器错误 0。
- 待复验状态：开发自测通过；四窗性能降级仍为明确未实现项，监督问题仍待独立复验。


## 内部追加迭代（TAB-GUARD-001，非监督编号）

- 原因：WAS-048 原先只验证 KeepAlive 保留未保存视图，关闭资产/上下文标签时没有通用的保存/放弃/取消保护。
- 修改内容：新增 `tabGuards.ts`，维护带响应式脏状态的标签守卫；App 关闭标签前聚合脏守卫并显示未保存弹窗，支持真实 `save` 成功后关闭、`discard` 后关闭、取消保留标签；动画事件、Settings 默认值和 TeamColor 遮罩接入守卫，动画页在脏状态阻止切换动作以免静默丢失。
- 涉及文件：`frontend/src/tabGuards.ts`、`frontend/src/App.vue`、`frontend/src/styles/main.css`、`frontend/src/views/{AnimationView.vue,SettingsView.vue,TeamColorView.vue}`、`tests/frontend_remediation_ui.py`。
- 测试命令：`npm --prefix apps/warfire_asset_studio/frontend run typecheck`；`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：typecheck 与 remediation UI PASS；浏览器新增事件后脏点出现，关闭弹窗包含取消/放弃/保存，取消保留事件，保存并关闭通过真实 timeline API 持久化且关闭标签；浏览器错误 0。
- 待复验状态：开发自测通过；Batch 等其他可编辑视图未全部接入，WAS-048 仍为部分通过，监督问题仍待独立复验。


## 内部追加迭代（TIMELINE-DRAG-001，非监督编号）

- 原因：WAS-018 事件/音效可编辑保存，但时间轴事件标记只能点击，不能直接拖拽到精确时间。
- 修改内容：事件轨道绑定指针事件容器；事件标记支持 pointerdown/move/up 拖拽、限制在 `[0, duration]` 并四舍五入 0.01s，支持左右方向键 ±0.05s；拖动进入 `timelineDirty` 并参与未保存关闭守卫；停用/卸载/重新加载时清理窗口监听。
- 涉及文件：`frontend/src/views/AnimationView.vue`、`tests/frontend_remediation_ui.py`。
- 测试命令：`npm --prefix apps/warfire_asset_studio/frontend run typecheck`；`python apps/warfire_asset_studio/tests/frontend_remediation_ui.py`。
- 测试结果：typecheck 与 remediation UI PASS；真实浏览器将选中事件拖至约 88% 时间轴位置，确认取消关闭后时间保持、保存并关闭后 API 返回的 `time_seconds` 与拖拽值误差 ≤0.02s；浏览器错误 0。
- 待复验状态：开发自测通过；WAS-018 工作副本更新为通过，监督问题仍待独立复验。


## 内部追加迭代（MASK-HISTORY-001，非监督编号）

- 原因：WAS-021 已支持遮罩像素编辑与保存，但缺少完整画笔撤销历史。
- 修改内容：TeamColor 编辑器保存已载入基线像素；每次指针笔画开始前压入最多 50 份 `ImageData` 快照，重做栈在创建新笔画时清空；工具栏撤销/重做与 ⌘/Ctrl+Z、⇧⌘/Ctrl+Shift+Z 操作同一历史；撤销回基线时重新比对像素并清除 `dirty`，重做后恢复脏状态；重新载入/保存/切换帧时重置历史。
- 涉及文件：`frontend/src/views/TeamColorView.vue`、`tests/ui_smoke.py`。
- 测试命令：`npm --prefix apps/warfire_asset_studio/frontend run typecheck`；`python apps/warfire_asset_studio/tests/ui_smoke.py`。
- 测试结果：typecheck 与 `UI_SMOKE_OK` 均通过；真实浏览器对遮罩画布执行像素笔画后，FNV 像素哈希在“编辑→按钮撤销→按钮重做→快捷键撤销→快捷键重做”准确回到基线与编辑哈希，保存按钮脏状态同步切换；浏览器错误 0。
- 待复验状态：开发自测通过；WAS-021 工作副本更新为通过，监督问题仍待独立复验。


## 内部追加迭代（TOOL-CONFIG-001，非监督编号）

- 原因：WAS-033 原先把全部工具配置按钮禁用，只能通过外部环境变量/自动发现修改路径，缺少界面化路径配置与重新检测闭环。
- 修改内容：新增 `GET/PUT /api/tools/config`；工作区 SQLite 保存 `blender_path`/`godot_path`/`unirig_manifest`/`kimodo_manifest` 覆盖。PUT 必须 `confirm=true`，校验绝对路径、可执行权限或 `.json` 清单文件；保存后立即执行环境探针。工具环境页为 Blender/Godot 提供“配置路径”、UniRig/Kimodo 提供“配置清单”，弹窗列出当前生效路径与来源并要求确认；Python/TRELLIS.2 保持禁用并说明原因。JobRunner 在任务开始时快照解析后的工具路径，运行中任务不受后续路径保存影响；工具文件不被安装/复制/修改。
- 涉及文件：`environment.py`、`api.py`、`pipeline.py`、`mounts.py`、`godot_sprite_verify.py`、`godot_mount_verify.py`、`cli.py`、`frontend/src/views/SettingsView.vue`、`types.ts`、`backend/tests/test_tool_config.py`、`tests/frontend_remediation_ui.py`。
- 测试命令：`python -m unittest test_tool_config test_supervision_environment -v`；`scripts/run_tests.sh`；`frontend_remediation_ui.py`。
- 测试结果：工具配置+环境共 14/14 PASS（含未确认 409、相对路径/无执行权限拒绝、假 Blender/Godot 版本 9.9、UniRig/Kimodo manifest 就绪、清空恢复环境路径）；后端全量 57 tests OK；真实浏览器配置弹窗与确认文案 PASS；未执行真实工具下载/安装。
- 待复验状态：开发自测通过；WAS-033 工作副本更新为通过，监督问题仍待独立复验。


## 内部追加迭代（TAB-GUARD-002，非监督编号）

- 原因：TAB-GUARD-001 只覆盖动画、Settings 与 TeamColor；Equipment、Mounts 与 Batch 仍有本地草稿可被关闭标签静默丢失。
- 修改内容：EquipmentView 增加装配草稿指纹与 `loadDraft/saveDraft/discard` 守卫；MountsView 增加组合名称/载体/骑手/选项指纹与切换保护、保存/丢弃守卫；BatchView 增加选项与当前行覆盖指纹、行切换保护、保存全部脏项守卫；Batch 行覆盖现在会显式发送空装备为 `null`、空模板为 `null`、空动作列表，修复无法清空旧覆盖的问题。
- 涉及文件：`frontend/src/views/{EquipmentView.vue,MountsView.vue,BatchView.vue}`、`tests/{frontend_remediation_ui.py,ui_smoke.py}`。
- 测试命令：`npm --prefix apps/warfire_asset_studio/frontend run typecheck`；`frontend_remediation_ui.py`；`ui_smoke.py`。
- 测试结果：typecheck PASS；Equipment 脏点/关闭弹窗/取消保留通过 remediation UI；Batch 与 Mounts 脏点/关闭弹窗/取消保留通过 ui_smoke；动画标签“保存并关闭”同时保存 Equipment 与 Animation 两个脏守卫，API 验证装备与时间轴均落盘；浏览器错误 0。
- 待复验状态：开发自测通过；WAS-048 工作副本更新为通过，监督问题仍待独立复验。


## 内部追加迭代（ACCEPTANCE-P6-001，非监督问题编号）

- 监督问题编号：无；本轮补齐的是 `docs/warfire_asset_studio/acceptance_results.csv` 中 WAS-003/006/009/012/036/039/049 七个验收缺口，不关闭、不修改 `.supervision/` 中 WAS-001–018 的任何 OPEN 状态。
- 问题原因：原验收台账 7 项仅部分通过——资产库无文件夹/多选批量导入；AI 建模无自动拆并组和拼版切分；骨骼页无权重笔刷与撤销；装备无收剑父级切换逐帧烘焙；Compare 无四窗与性能降级；检查页无破洞修复/安全减面；性能探针只有 JS 堆，缺统一内存/进程组 RSS/切换延迟。
- 修改内容：
  - 资产库：新增 `webkitdirectory` 文件夹输入、多 GLB 输入、目录递归拖放、逐个真实上传/进度/失败汇总，并把成功 `asset_id` 合并到共享批量选择。
  - AI 建模：按目录/文件名/中英文视图后缀归并并规范 `view_label`；勾选参考图真实拆出/合并（复制成功后清理原引用）；Canvas 2×2 真实切片预览，只有确认后才上传切片并可按勾选移除原拼版引用。
  - 权重笔刷：GlbViewer 增加直接三维射线拾取、笔刷光标与 35ms 节流；RiggingView 支持增加/减少/平滑、半径/强度、500 笔、撤销/重做、未保存守卫；新增 `edit_weights.py`，Blender 内按世界半径平滑衰减修改权重、Top-4 截断与归一化、未绑定顶点阻断、25°测试骨变形复检；候选预览不改变 latest，确认后复用 candidate 发布。
  - 收剑烘焙：`apply_equipment.py` 保存校准偏移矩阵；`apply_actions.py` 建立固定 `WAS_Bake_*` 辅助骨并在所有动作中烘焙轨迹，`draw_weapon` 切换帧保持世界姿态后逐帧对齐 `sheath.R`；同时为每个动作补齐未动画通道默认 rest 关键帧，修复 Blender 多动作导出残留姿态污染。EquipmentView 增加候选预览、播放与确认发布。
  - 网格修复：新增 `mesh_repair.py` 与 `mesh_repair` Job 管线：位置焊接后闭孔 `holes_fill`/`triangle_fill`、法线重算、Decimate 安全减面，检查材质/UV/蒙皮并与源拓扑对比；预览只写 candidate，确认后复用候选发布；InspectView 启用选项、预览、取消与应用。
  - Compare/性能：CompareView 重做为真实 2/4 窗、A–D 独立资产/版本、共享/独立镜头与播放、统一真实比例；真实 rAF 每 1.2s 滑窗采样，连续两窗 >50ms 自动降级并保留 C/D 选择与恢复；`memory_probe.py` 记录硬件/统一内存/视口/进程组 RSS/切换延迟；`p6_remediation_ui.py` 持久化四窗 Metal 采样。
- 涉及文件：`apps/warfire_asset_studio/frontend/src/components/GlbViewer.vue`、`frontend/src/views/{LibraryView,GenerationView,RiggingView,EquipmentView,InspectView,CompareView}.vue`、`frontend/src/store.ts`、`backend/warfire_asset_studio/{api,pipeline}.py`、`backend/warfire_asset_studio/blender_scripts/{mesh_repair,edit_weights,apply_actions,apply_equipment}.py`、`backend/tests/test_p6_remediation.py`、`tests/{p6_remediation_ui,memory_probe}.py`、`docs/warfire_asset_studio/{PROGRESS,PERFORMANCE,QA_RESULTS}.md`、`docs/warfire_asset_studio/acceptance_results.csv`、`docs/{STATUS,ENVIRONMENT,PROJECT_LOG}.md`、`apps/warfire_asset_studio/README.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`。
- 测试命令：`apps/warfire_asset_studio/scripts/run_tests.sh`；`PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/{ui_smoke,frontend_remediation_ui,p6_remediation_ui,memory_probe}.py`；`scripts/build_app.sh release`；`scripts/install_app.sh "$HOME/Applications" --no-build`。
- 测试结果：后端 **61 tests OK（106.751s）** + Vue typecheck/Vite build；`UI_SMOKE_OK`、`FRONTEND_REMEDIATION_UI_OK`、`P6_REMEDIATION_UI_OK` 浏览器错误均 0；`test_p6_remediation` 4/4（破洞边界边 4→0、减面 5504→3026、权重笔刷归一化/未命中失败、收剑辅助骨导出重导入切换帧误差约 5×10⁻⁷）；`memory_probe.py` 5 标签×20 次 JS 堆 +513,116 bytes、Chrome RSS 1164.59→1176.47 MB、后端 RSS 66.34→66.36 MB、切换平均 28.56ms/最大 208.32ms、循环 61/61 最终 0、音频 0/0；四窗 Metal 16.7ms/60fps（74 帧样本）；Release App 64.15 MiB / 磁盘 71M 并已安装，安装副本导入新后端脚本复核通过。
- 待复验状态：开发自测通过；7 个验收缺口的工作副本改为通过，等待监督者/负责人独立复验；WAS-001–018 监督问题仍 OPEN，未自行关闭；真实付费单件、正式复杂美术人工审核、Tauri 原生窗口人工逐项交互、独立 GPU 显存/长时间浸泡仍未完成。


## SUP2-01/02/09 打包与运行态安全整改（非关闭记录，待监督独立复验）

- 监督问题编号：SUP2-01、SUP2-02、SUP2-09（只记录开发整改，不关闭监督问题）。
- 问题原因：旧 release `.app` 携带 Homebrew `.venv` 与测试/缓存，Python 动态链接 `/opt/homebrew`；target bundle 签名未强制验证、安装脚本 `|| true` 吞签错；sidecar 继承整份环境、令牌虽走 env 但后端子进程边界需配合白名单；安装/升级无安全旧 sidecar 清理；无固定运行时/第三方许可与 SBOM。
- 修改内容：
  - 新增 `scripts/package_runtime_lock.json`、`package_payload.py`、`package_sign.py`、`package_verify.py`、`package_cleanup.py`；运行时固定为 CPython 3.13.18（PBS 20261215）与 24 个 wheel，按 SHA-256 校验，只复制运行必需文件；构建时生成 SPDX 2.3 SBOM、锁文件副本、通知与许可证。
  - `build_app.sh` 改为强制 `npm ci`、Cargo `--locked`、干净载荷 override、签名后强制 `codesign --verify --deep --strict`、自重定位运行冒烟与残留检查；`install_app.sh` 去掉 `|| true`，加入 staging→原子替换→失败回滚→`.previous` 备份。
  - `sidecar.rs` 重写启动环境为最小白名单，`WAS_API_TOKEN` 只走 env 并在日志脱敏，令牌不进 argv；显式设置 `PYTHONDONTWRITEBYTECODE=1`、`-P`、`WAS_PARENT_PID`，进程组退出清理、pid 注册与异常退出监视线程。
  - 调试/安装清理仅匹配 Python 解释器前缀 + `-m warfire_asset_studio`/`__main__.py` 精确签名；`--installed` 只处理 PPID=1、安装 bundle 内后端与 Tauri 子进程，`--workspace` 支持测试定向清理。
  - README 更新打包/安装/运行时边界，移除 `launchctl setenv ARK_API_KEY` 建议；新增 `docs/warfire_asset_studio/PACKAGING.md` 与 `THIRD_PARTY_NOTICES.md`、`resources/licenses/`。
- 涉及文件：`apps/warfire_asset_studio/scripts/{build_app.sh,install_app.sh,package_runtime_lock.json,package_payload.py,package_sign.py,package_verify.py,package_cleanup.py}`、`src-tauri/src/sidecar.rs`、`THIRD_PARTY_NOTICES.md`、`resources/licenses/*`、`README.md`、`docs/warfire_asset_studio/PACKAGING.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`。未修改 `backend/`、`frontend/`、`.supervision/`。
- 测试命令：`apps/warfire_asset_studio/scripts/build_app.sh release`；`codesign --verify --deep --strict --verbose=2 "$APP"`；`package_verify.py "$APP" --smoke`；`package_sign.py "$APP"`；`package_cleanup.py --orphans|--workspace ...|--installed --verify-none`；临时目标 `install_app.sh <tmp> --no-build` 连续两次及最终校验失败故障注入；父进程死亡监视探针；`cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml`。
- 测试结果：release bundle 约 82.16 MiB / 87M；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=1733 macho=98 symlinks=0 sbom_packages=514 bytes=86984215`；`WAS_RELOCATED_SMOKE_OK`；`codesign --verify` valid；两次临时安装均通过并生成 `.previous`、无隐藏 staging 残片；workspace 清理测试确认只杀目标后端、无关 Python 存活；orphan PPID=1 清理测试通过；注入最终副本校验失败时旧 App inode 原位恢复且签名有效；父进程退出后后端 2s 内自行退出；Rust sidecar 8/8 单测通过（env 白名单、无命令行令牌、日志脱敏、0600 pid、进程组终止、bundle 布局等）。
- 待复验状态：待监督者独立复验 SUP2-01/02/09；A11y/UI、后端最终全量、真实复杂资产、人工桌面窗口与最终安装由主代理统一收口，本文不宣称监督关闭。

## 前端多标签隔离、失败恢复、P4 确认接入与 A11y 收口（2026-12-26，非关闭记录）

- 监督问题编号：SUP2-05、SUP2-07、WAS-011 残余、A11y 收口项及 P4 服务端确认 UI 接入（均待监督独立复验，不自行关闭）。
- 问题原因：KeepAlive 后台视图仍读全局 `selectedAsset`，切换资产会重载/清草稿；`GlbViewer` watcher 不看 `componentActive`，Blob lease 与 SkeletonHelper 清理不完整；`initializeStore` 与资产库导入刷新存在旧响应覆盖；Inspect 未检查失败 job 仍弹成功；Equipment `applyAssembly` 的内层 `saveDraft` 提前释放 `busy`；Animation 音频 fetch/timeline 请求缺少 active/generation 防护；TeamColor 未监听 version、失败时先清 dirty、帧请求无序号、快捷键未排除输入框；Compare 离屏窗仍计入性能采样；Generation `ensureRefUrl` 卸载后可能创建 Object URL；Rigging 固定 guard key 与 legacy 可点 div 键盘语义不足。
- 修改内容：
  - 新增 `tabAsset.ts`，资产页按标签创建时固定自己的 `assetId`，通过标签绑定解析只读资产；Inspect/Rigging/Equipment/Animation/TeamColor/Export 改用标签资产，guard 使用 `view:assetId:instanceUid` 唯一 key；`tabGuards.ts` 改为可注册多守卫并按 `tabKey`/`assetId`/`path` 匹配，支持单标签多资产 key 不覆盖；Equipment 额外保留 `source_glb`/`source_glb_relpath`/`source_glb_sha256` 等外部依赖字段。
  - `store.ts` 为 `initializeStore` 增加 single-flight 与本地 UI 状态预读，为资产列表/单资产请求增加序号防旧响应覆盖；`apiBlob`/缓存支持 AbortSignal，卸载或 URL 切换中止未完成请求并释放/撤销对象 URL。
  - `GlbViewer.vue` 在 `componentActive=false` 时拒绝启动加载、取消在途加载、停 RAF/播放/监听；已加载模型保留共享 lease 避免切回重复下载，卸载/URL 变化/过期/失败时清理；SkeletonHelper 几何与材质显式 dispose。
  - Inspect 仅 `job.state==='passed'` 才成功；Equipment apply 全程保持 busy、阻止重复提交和编辑并在失败后保留草稿；Animation 失败加载清空旧 timeline 并阻止保存、音频 await 后复核 active/可见与请求序号；TeamColor 监听 `version.version`、帧/渲染请求序号、失败/重载失败保留 dirty 与像素、成功后才清 dirty，Ctrl+Z 排除输入框；Compare 仅四个活跃窗全部可见时采样，离屏/隐藏暂停；Generation 引用图 URL 创建前校验 mounted/active/epoch/ref 仍存在。
  - GenerationView 接入新 P4 契约：simulated/live 预览、服务端 confirmation snapshot/nonce/fingerprint、闸门 reason_code、成本上限/估算、一次性确认过期倒计时、漂移错误、默认 simulated、`not_submitted` 重试/取消 UI；不展示任何 key。
  - A11y：Rigging 选中骨 ID 使用 `--on-accent-muted`；Library 列表行 tabindex/Enter/Space 与关闭按钮 aria-label；Animation 改用独立 `action-select` 按钮（避免嵌套交互）并补 slider ARIA/方向键；Equipment socket/装配项键盘语义；Generation group/ref 键盘可达及三个弹窗关闭 aria-label；Settings 快捷键说明与 App 实际 Esc/F/Space 对齐。
- 涉及文件：`frontend/src/{store.ts,api.ts,tabAsset.ts,tabGuards.ts}`、`frontend/src/components/GlbViewer.vue`、`frontend/src/views/{InspectView,RiggingView,EquipmentView,AnimationView,TeamColorView,CompareView,GenerationView,LibraryView,ExportView,SettingsView}.vue`、`tests/{frontend_remediation_ui,p6_remediation_ui}.py`。
- 测试命令：`PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" npm --prefix apps/warfire_asset_studio/frontend run build`；`... python apps/warfire_asset_studio/tests/ui_smoke.py`；`... frontend_remediation_ui.py`；`... p6_remediation_ui.py`（连续两次）；`python apps/warfire_asset_studio/tests/memory_probe.py`（两次顺序独立运行）。
- 测试结果：typecheck/build PASS（既有 GlbViewer >500KB chunk 警告）；`UI_SMOKE_OK` 18 截图 0 浏览器错误；`FRONTEND_REMEDIATION_UI_OK` 13 路由 @480px、多资产标签/失败/慢响应/音频竞态/TeamColor/Ctrl+Z/Compare/Generation 新反例通过，0 浏览器错误；`P6_REMEDIATION_UI_OK` 连续 2/2 干净临时 workspace 通过（含默认 simulated 确认弹窗/闸门文案、Generation 卸载后引用图 URL 泄漏反例、Compare 离屏暂停）；`MEMORY_PROBE_OK` 两次均 5 标签×20 次、循环 61/61、blobUrlsCreated=5、activeBlobUrls=5（≤8）、JS heap 最终增长约 335KiB。
- 待复验状态：开发自测通过，以上监督项与验收缺口仍待监督者独立复验。主代理需在 `App.vue` 收口：`<KeepAlive :max="8">` 对超过 8 个未保存资产标签仍会淘汰最旧视图，建议改为不设上限或 `Math.max(24, store.openAssetIds.length + 8)`；可向 `guardsForTab/tabHasUnsavedChanges` 传入 `tabKey`（已支持），并检查多标签时 `.tabsbar` 在 480px 的水平滚动/裁切样式。


## 第二轮监督残余最终收口与隔离复验（2026-12-26，非关闭记录，待监督独立复验）

- **监督问题编号**：SUP2-01～10、WAS-001/002/004/007/008/011/013/015/018（按第二轮残余逐项）；同时回应 HANDOFF_ROUND2 第 9 项 P6 干净副本竞态与第 16 项 A11y 收口。所有问题仍为 **OPEN / 待监督独立复验**，开发方未关闭。
- **前置说明**：本文件此前关于 `App.vue` KeepAlive max=8、480px tabsbar 溢出、最终 61 项/安装仍待主代理收口的记录，已由本节最终收口覆盖；主代理已完成动态 KeepAlive 上限、窄屏 tabsbar 修正、`a11y_ui.py` 正式入库、85 项后端与最终 82.18 MiB 包重装。

| 监督编号 | 原因 | 修改内容与涉及文件 | 测试命令 / 实际结果 | 待复验状态 |
|---|---|---|---|---|
| SUP2-01 / WAS-001 | `actions` 缓存键只含 definitions，改 socket `local_transform` 仍命中；缓存命中未验全部 manifest 文件哈希 | `pipeline.py`：`make_cache_key("actions")` 纳入 sockets（含 local_transform 等）；`_manifest_matches_version` 校验 schema/version/asset/operation/glb 路径与 `manifest.files` 边界/存在/SHA-256/字节数；重建被篡改缓存 | `.supervision/tests/round2_targeted_regressions.py` → key1≠key2 PASS；`test_round2_core.py` 缓存篡改回归 PASS；全量 85/85 | 待独立复验 |
| SUP2-02 / WAS-004 | 当时机器残留 3 个 PPID=1 后端（其中 2 个旧进程 argv 含 `--token`）；running 取消在 job/row 两次落库间仍有崩溃窗口；安装/测试缺旧 sidecar 清理 | 已按 PID 精确清理旧进程；`db.py` 新增 `finalize_cancelled_job`/`_apply_cancelled_job_state` 单事务原子收口 job+batch/render/mount，`recover_interrupted_jobs` 对带 `cancel_requested` 的 running job 重启收口；`pipeline.py` CancelledJob 改调用原子函数；`subprocess_env.py` 剥离敏感 env；`package_cleanup.py` 仅匹配 Python+精确模块签名，`install_app.sh`/`build_app.sh`/`run_tests` 边界接入清理与 `--verify-none`；`__main__.py` 父 PID 监视；针对最终全量复跑暴露的 `job_events(job_id, seq)` 并发 UNIQUE 冲突，`append_event` 与 `recover_interrupted_jobs` 均以 `BEGIN IMMEDIATE` 在写锁内分配 `MAX(seq)+1`，并新增 24 并发回归；`package_cleanup.py --installed` 补 dead-parent registered orphan 判定以匹配帮助语义，新增正式 `test_package_cleanup_matches_only_warfire_backend_python` 覆盖真/假匹配与不误杀普通 Python/shell/rg；真实进程探针验证 `--workspace`/`--all` 只杀目标后端且 decoy Python 存活、`--verify-none` 检出但不杀进程 | `test_round2_core.py::test_running_cancel_finalize_and_restart_recovery_are_atomic` PASS（含禁止旧 split finisher 调用）；`adversarial_state_machine.py` PASS；`package_cleanup.py --all --verify-none` → found=0/residual=0；`ps`/lsof 目标端口无残留、无 PPID=1 Python | 待独立复验 |
| SUP2-03 | Release `.app` 依赖 Homebrew Python.framework，target `codesign --verify --deep --strict` 失败，`install_app.sh` 用 `|| true` 吞错，缺 SBOM/许可证 | `scripts/package_runtime_lock.json` 固定 PBS 20261215/CPython 3.13.18 + 24 个 SHA-256 wheel；`package_payload.py`/`package_sign.py`/`package_verify.py`/`package_cleanup.py` 实现自包含载荷、SBOM/许可证/锁文件、由内到外签名、严格验签、迁移路径真实启动；`build_app.sh` 强制 npm ci、Cargo `--locked`、验签；`install_app.sh` 去 `|| true`，staging 原子替换/失败回滚/保留 `.previous`；`sidecar.rs` 最小环境+env 令牌 | 主构建与隔离副本均 `WAS_BUNDLE_VERIFY_OK files=1733 macho=98 sbom_packages=514`、`WAS_CODESIGN_OK`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign --verify --deep --strict` PASS、安装/迁移复核 PASS；包 82.18 MiB/87M；`package_cleanup --all --verify-none` 0 残留；Rust 8/8 | 待独立复验 |
| SUP2-04 | P3 时间轴只改 `manifest.events`，`events.json`/`manifest.sounds` 与音效不重建，字段 `type`/`event_type` 不一致；Godot 事件断言为固定步数模拟；非循环仍 fmod；遮罩编辑未重验 | 新增 `render_events.py` 原子同步 manifest/events/sounds 与打包音频并统一 `event_type`；PUT timeline 失败回滚；`godot_sprite_verify.py` + `resources/godot_acceptance/{sprite_acceptance.gd,verify_sprite.gd}` 改为真实 AudioStreamPlayer/事件派发验收，非循环不 fmod、循环不双响；PUT mask 重打包后调用 `reverify_render_after_mask_edit` 走图集+Godot 重验 | `test_p3_render.py` 4/4 PASS；全量 85/85；监督/回归含异常回滚、音频哈希一致、真实播放/事件单次触发 | 待独立复验 |
| SUP2-05 / P5 | 合成删除骑手原动作并伪造固定 0–12 帧模板；不校验请求 action（`elbow_test` 骑手接受 `definitely_missing_action`）；root/hips 检查在 Blender 5 下可能假通过；Godot 只统计 `:position` | `mounts.py`/`compose_mount.py` 保留并映射真实骑手 action，仅去掉 root/hips 位移副本，记录 action 来源/指纹；`validate_combination` 校验 `available_actions`，缺失 409 `rider_action_unavailable`；Blender evaluator 逐帧校验 root/hips；`godot_mount_verify.py` 校验真实 bone tracks、座位世界变换、两套骑手骨架与轮轴；组合锁定 `mount_version`，不可变 releases+原子发布；API `MountCombinationPatch.mount_version` | `test_p5_mounts.py` 7/7 PASS；`.supervision/tests/round2_p4_p5_scope_probe.py` → invalid action status=409 `rider_action_unavailable`、accepted=false；全量 85/85 | 待独立复验 |
| SUP2-06 / WAS-007/008 | 合法 JSON 语义损坏派生 manifest 仍 ready+auto_bind；`materials[0]...baseColorTexture.index=99`（textures=[]）仍 `inspect_glb` ok | `batch.py` 强制派生 manifest schema/version/asset/operation/glb+files 哈希与可校验 `inspection`（缺失即 `manifest_corrupt`）；`glb_inspect.py` 补齐 material 全部 textureInfo、primitive material、camera、targets、images/samplers、skins、animations channel/sampler 等嵌套索引校验；API 结构化 400 | `.supervision/tests/round2_targeted_regressions.py` 3/3 PASS（material index 拒绝、semantic manifest blocked）；`test_round2_core.py` 对应回归 PASS；全量 85/85 | 待独立复验 |
| SUP2-07 / WAS-002/013/015 | 外部装备 glb_path 未持久化，后续其他槽位局部覆盖丢几何、非对象 override 500；DB activate 成功写 `published/current.json` 失败造成 latest 与指针分裂；preview 可能通过恢复 publishing 改 latest；candidate 正式复用未刷新 manifest | `pipeline.py` 持久化外部装备可重定位副本+源 SHA-256 并合并复用，非对象装备 4xx；`db.py` SCHEMA_VERSION=9 新增 activation outbox，`_activate_version_consistent` 指针先写/DB 幂等提交/失败回滚指针/启动与发布前列对账；`_find_reusable_version(preview=True)` 不恢复 publishing；正式复用同步 manifest `publication_state=published`；`promote_version`/`_publish_version`/恢复均接入 | `test_round2_core.py` 外部装备/outbox/候选发布回归 PASS；`.supervision/tests/round2_delivery_consistency_probe.py` → split=false、pointer=db=v0002、仅 1 条 publish audit；`adversarial_publish_recovery.py` / `adversarial_equipment_merge.py` PASS；全量 85/85 | 待独立复验 |
| SUP2-08 / P4 | fal 队列/Rodin/TRELLIS 为未实现桩；preview/确认未绑定 endpoint/api_base，live gate/确认可绕过或漂移；缺 Key 写 unknown 卡死；0.35s 无退避轮询 | 新增/改造 `generation_contract.py`、`generation_gate.py`、`generation.py`、`resources/generation_providers.json`、`docs/warfire_asset_studio/GENERATION_API_WIRING.md`；`FalQueueTransport.submit/status/download/cancel` 实现且有可注入 HTTP client；provider/api_base/endpoint/model/request body/refs hash 写入服务端确认快照并一次性 nonce 绑定；`live_confirmed` 布尔不授权；缺 Key/transport 标 `not_submitted` 可取消/重试；accepted 查询前复检 gate；指数退避/停止；API 接 preview mode/confirmations/batch nonce/retry，前端 GenerationView 接通 | `test_p4_generation.py` 11/11 PASS；`round2_p4_p5_scope_probe.py` → providers=rodin/trellis/ark_hyper3d，`fal_transport_incomplete=false`；全量 85/85；**真实付费未执行** | 待独立复验（真实调用另列未执行） |
| SUP2-09 / P6 UI | 干净隔离副本 `p6_remediation_ui.py` 批量导入后资产卡仍 loading；多标签受全局 selectedAsset/KeepAlive max=8/固定 guard key 污染；Inspect 失败弹成功、Equipment busy 提前释放、Animation/TeamColor/Compare/Generation 竞态或泄漏 | `store.ts` initializeStore single-flight+请求序号与 data-store-ready；`tabAsset.ts` + `tabGuards.ts` 多守卫/按 tab+asset 唯一 key；`App.vue` 动态 KeepAlive 上限与 480px tabsbar 修正；`GlbViewer.vue` 失活拒绝加载/取消/停绘制/释放，Inspect/Equipment/Animation/TeamColor/Compare/Generation 逐项加 state/seq/active/dispose 防护；`App.vue` 修 `activateTab` 不再 `await selectAsset` 后才 `router.push`（改为同步选资+立即推路由+后台加载并捕获错误），避免慢加载后的旧路由覆盖用户新导航；`p6_remediation_ui.py` 将拆并组断言改为等待最终 API 状态（1/1、2/0）与 UI 空闲态，去除中间空组竞态，无 sleep 掩盖；`frontend_remediation_ui.py` 新增 >8 缓存视图压力序列并验证最早 rig Equipment 未保存草稿仍保留 | 隔离副本 `p6_remediation_ui.py` **2/2 PASS**（各 6 截图、0 错误；首跑暴露的拆并组中间态竞态修复后复跑 2/2）；`frontend_remediation_ui.py` PASS（13 路由@480、77/77 循环、0 错误）；`ui_smoke.py` 18 截图 0 错误；`memory_probe.py` +332,868B、循环 61/61、blob 5/5；全量 85/85 | 待独立复验 |
| SUP2-10 / A11y/安全/模板/文档 | 子进程继承敏感 env；浅色对比/缺失状态样式/Toast 遮挡/快捷键与焦点可访问性不足；模板运行时 SQLite seed 漂移；文档含“P0–P6 完成”与旧 61 项/64.15M 口径 | `subprocess_env.py` 白名单并剥离敏感变量（接入 pipeline/environment/godot_verify/P3/P5 调用）；`a11y.ts` + `App.vue`/`styles/main.css`/`TasksView.vue` 修语义色/焦点陷阱/inert/恢复/键盘/Toast/合法 tab/任务行图标；`templates.py`/`db.sync_template_library` 按 bundle SHA 重播种+交叉校验；新增正式 `tests/a11y_ui.py`；更新 ADR-0028/STATUS/ENVIRONMENT/PROGRESS/QA/PERFORMANCE/PACKAGING/README 口径 | `a11y_ui.py` → A11Y_UI_OK（浅色 5.06–6.52:1、模态/快捷键/Toast/任务行/tab 全通过、0 错误）；`test_round2_core.py` 模板重播种/交叉引用 PASS；`subprocess_env` 单测/安全探针 PASS；文档链接与 `git diff --check` 结果见 TEST_RESULTS | 待独立复验 |

- **本轮新增/更新的正式回归**：`backend/tests/test_round2_core.py`（11 项，含 socket 缓存、语义 manifest、材质索引、外部装备、outbox 一致性、running 取消原子/恢复、模板重播种）、`test_p3_render.py`（4）、`test_p4_generation.py`（11）、`test_p5_mounts.py`（7）、`tests/a11y_ui.py`（新增正式 UI 可访问性套件）、`tests/p6_remediation_ui.py`（拆并组最终态等待修复）、`tests/frontend_remediation_ui.py`、`tests/ui_smoke.py` 等。
- **最终验证命令与结果摘要**：最终隔离副本首次全量跑在 P2 重试用例暴露 `job_events UNIQUE(job_id, seq)` 并发冲突；修复并加 24 并发回归后重跑 `scripts/run_tests.sh` → **85 tests OK（172.150s）** + 前端 typecheck/build PASS；`cargo test --locked` → **8/8**；顺序真实浏览器 `ui_smoke`（18 截图/0 错误）、`frontend_remediation_ui`（13 路由@480/0 错误）、`p6_remediation_ui`（2/2，各 6 截图/0 错误）、`memory_probe`（+332,868B、61/61、5/5）、`performance_probe`（8×12×2 渲染 15.667s、峰值 80.2MB）、`a11y_ui`（A11Y_UI_OK）；`scripts/build_app.sh release` → 82.18 MiB/87M、1733 files/98 Mach-O/514 SBOM、`WAS_CODESIGN_OK`、`WAS_BUNDLE_VERIFY_OK`、`WAS_RELOCATED_SMOKE_OK`；临时目标安装/验签/清理与主工作区 `~/Applications` 最终安装均通过，`package_cleanup --all --verify-none` found=0/residual=0。
- **待复验状态**：本轮修复与自动化证据全部为开发方自测，**所有监督问题仍 OPEN，等待监督者独立复验**。未提交、未推送、未修改 `.supervision/`；真实付费调用、正式复杂美术人工审核与 Tauri 原生桌面人工验收未执行。


## 第三轮监督整改最终收口与隔离复验（2026-12-26，交付时点记录；R3-01/02/03 后续由第四轮关闭）

- **监督问题编号**：R3-01～R3-13；第三轮交付时点均待独立复验，开发方未修改 `.supervision/`。R4 已独立关闭 R3-01/02/03，其余残余转列 R4-01～R4-06 非阻断 S2/S3。
- **本轮新增/修改文件**：
  - 主后端：`backend/warfire_asset_studio/{pipeline.py,db.py,api.py,batch.py,glb_inspect.py,render_events.py,godot_sprite_verify.py,templates.py,subprocess_env.py,generation.py}`；`backend/tests/{test_round2_core.py,test_round3_core.py,test_p3_render.py,test_p4_generation.py,test_p5_mounts.py,test_supervision_remediation.py}`。
  - P5：`mounts.py`、`blender_scripts/compose_mount.py`、`godot_mount_verify.py`、`test_p5_mounts.py`。
  - 打包：`scripts/{install_app.sh,package_payload.py,package_verify.py}`、`THIRD_PARTY_NOTICES.md`、`docs/warfire_asset_studio/PACKAGING.md`、`tests/{package_install_rollback.py,package_sbom_licenses.py,package_source_sync.py}`。
  - 前端：`frontend/src/{App.vue,a11y.ts,store.ts,tabGuards.ts,components/GlbViewer.vue,styles/main.css,views/{TasksView,AnimationView,TeamColorView,CompareView,GenerationView,SettingsView}.vue}`、`tests/{frontend_remediation_ui.py,a11y_ui.py,p6_remediation_ui.py,generation_ui_regression.py}`。
  - 文档：`docs/{STATUS.md,ENVIRONMENT.md,PROJECT_LOG.md}`、`docs/warfire_asset_studio/{PROGRESS.md,QA_RESULTS.md,PERFORMANCE.md,PACKAGING.md}`、`apps/warfire_asset_studio/README.md`。

| 问题 | 原因 | 修复内容 | 测试/实际结果 | 状态 |
|---|---|---|---|---|
| R3-01 | 最终代码改动后未重建/重装，包内 `generation.py` 落后于工作树 | 全部修复后重建 Release/安装；新增可重复执行的 `package_source_sync.py` 逐文件比较 worktree/Release/installed 后端源码 | 自测 4/4；主工作区与隔离副本均 30/30 文件 SHA-256 完全一致，missing/extra/mismatch 均为空；`generation.py`=`402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`；严格 codesign/smoke 通过 | 待复验 |
| R3-02 | `install_app.sh` staging 前失败时 rollback 无条件移走/删除旧 App | rollback 仅 `ROLLBACK_READY=1 && BACKUP_NEW` 时执行；trap 幂等保原退出码；staging/rename/最终校验全过程备份恢复 | `package_install_rollback.py` 7/7 PASS（ditto/staging codesign/staging verify/rename/final codesign/final verify/success） | 待复验 |
| R3-03 | 渲染缓存读取错 fps、只查存在、不验 quality/godot/atlas/frame 哈希，硬编码成功 | `pipeline._validate_render_cache_candidate` 全字段/全文件校验；`RENDER_ALGORITHM v2`；frame_count 入键；失败淘汰缓存并重渲染 | `test_round3_core` 缓存篡改单测 + `test_p3_render` API 真实重渲染；`round3_render_cache_bypass_probe.py` PASS | 待复验 |
| R3-04 | 时间轴更新不重跑 Godot 并保留旧 godot.ok；遮罩先写后验无回滚；锁不统一 | 时间轴 staging+`reverify_render_after_edit`；遮罩 staging/质量/Godot 后目录原子替换；失败回滚原目录+`edit_audit.jsonl`；共享可重入 `render_edit_lock` | `test_p3_render` 6/6（含时间轴/遮罩失败 409 原字节不变、成功审计/报告/无 staging）；隔离 100/100 | 待复验 |
| R3-05 | pose 仅字符串元数据；vehicle/chariot 空 wheels；轮轴弱检查且左右可跨动作；组合创建/发布竞态 | pose 枚举+实际动画变换；profile/combine 均禁空 wheels；轮轴轴/方向/滚动比/同步/同动作/逐帧检查；组合创建/发布单事务/原子目录 | `test_p5_mounts` 11/11 + mount profile API 门禁测试；隔离 100/100 | 待复验 |
| R3-06 | 上传→自动分组存在部分组中间态，p6 只等组存在不等 2 refs | Generation 上传 staging+可观察完成态；p6 等待 2 refs + 全部空闲/已同步；拆并期间全控件锁/守卫 | 隔离副本 p6 **4/4 PASS**（每次全新 workspace，6 截图，0 错误，footman=2）；`generation_ui_regression.py` PASS（5 截图/0 错误） | 待复验 |
| R3-07 | 激活无 per-asset 锁/CAS；current.json 固定 tmp；aborted outbox 重启可自动发布 | 可重入 per-asset 文件锁 + pointer CAS；`_write_json` 唯一临时文件+file/dir fsync；aborted 禁止恢复自动激活；`_recover_publishing_versions` 清理 aborted publishing | `test_round3_core` 并发激活/两次重启 aborted 回归 PASS；`round2_delivery_consistency_probe`/`adversarial_publish_recovery` PASS | 待复验 |
| R3-08 | action `manual_ids`/source metadata 在缓存查询之后计算且缓存命中未校验保护逻辑 | 查缓存前计算并纳入 `manual_ids`、`source_actions`、`source_action_metadata`；缓存命中前校验 manifest 的动作保护逻辑 | `test_round3_core` action cache 回归、`test_round2_core`、隔离 100/100 | 待复验 |
| R3-09 | 外部装备替换继承旧 hash；旧 `id` 别名丢依赖；派生 manifest 身份/rig/bytes 弱校验；glTF 扩展索引与文件依赖交叉缺失 | 新显式 `glb_path` 覆盖旧依赖并重算 hash；兼容旧 `id` 别名；强制 manifest version/asset_id/operation/inspection.rig/rig.bones/files[].bytes 与 assembly↔files；faulty 数据统一 `manifest_corrupt`；补齐 textures/Draco/materials_variants/GPU instancing/lights 索引校验 | `test_round3_core` 7 项 + `test_round2_core` 13 项 + `record` 探针；隔离 100/100 | 待复验 |
| R3-10 | 模板音效路径修改后 `/api/sounds`、timeline、渲染仍读旧 SQLite 库，缺音效静默跳过 | `_sound_library_public`/`sound_file`/`render_events._sound_library` 统一 `db.sync_template_library`；渲染打包用 `_build_sound_entries`，缺失/未知/非法音效硬失败 | `test_round3_core` 模板音效同步与缺音效硬失败 PASS；`test_p3_render` 真实音效渲染 PASS | 待复验 |
| R3-11 | Cargo 377 crate `licenseDeclared/licenseConcluded=NOASSERTION`、`licenses/rust` 为空、验证器不阻断 | `package_payload.py` 校验本地 Cargo registry `.crate` SHA-256 并读取真实 Cargo.toml/许可证生成逐 crate 文件；`package_verify.py` 阻断 Cargo NOASSERTION、空 `licenses/rust` 或缺失 crate | `cargo fetch --locked` 后 `package_sbom_licenses.py` 16/16 PASS；最终包 377 crate、613 license files+36 metadata、SBOM 514 包；`package_verify --smoke` PASS | 待复验 |
| R3-12 | 关闭标签不 prune KeepAlive/缓存；TeamColor saving Undo；Generation 初始化/拆并竞态；await 后 attach；空 URL RAF；Compare 仅 pointer；移动抽屉/48dp/Toast/modal Ctrl+Z/Settings recheck 吞错 | App.vue KeepAlive include 精确 prune；视图卸载释放 bitmap/undo/audio/URL；saving revision 守卫；Generation provider/group ready 与 transfer 锁；Tasks/Animation active/epoch；GlbViewer URL 校验；Compare 键盘；抽屉 inert/焦点+48dp；Toast 焦点；Settings recheck 全子探针失败不报成功 | 隔离副本 frontend remediation/a11y/generation regression/P6×4 全 PASS；`frontend_remediation_ui.py` 新增 Settings 500 注入与 KeepAlive prune 断言 | 待复验 |
| R3-13 | `subprocess_env` extra 仅过滤 WAS/ARK/VITE，漏 FAL_KEY | extra 统一拒绝 `*_KEY`/`*_TOKEN`/`VITE_*`（含 FAL_KEY） | `test_round2_core.test_subprocess_environment_strips_service_secrets` 扩展 FAL/MY_TOKEN/CUSTOM_KEY PASS | 待复验 |
| S3/文档 | 监督复验时进度文档写 85 而实际 discover=86；后续新增 Round3 回归后当前实际 100；旧包口径过期 | 同步当前 100 tests、85.16 MiB/92M、2382 文件、377 Cargo crate、Cargo 许可与新增回归；保留真实未执行边界 | `tools/check_docs_links.py` 与 `git diff --check` 在 TEST_RESULTS 记录 | 待复验 |

- **最终隔离验证**：`run_tests.sh` → **100 tests OK（198.737s）** + 前端 build 962ms；Rust 8/8；9 个监督探针 PASS；SBOM 16/16、安装回滚 7/7、源码/包同步自测 4/4 且 30/30 匹配、UI smoke 18 图、frontend remediation 13 路由/0 错误、Generation regression 5 图、P6 4/4、a11y、memory +313,072B、performance 渲染 15.363s/峰值 80.6MB；Release 85.16 MiB/92M、2382 files/98 Mach-O/514 SBOM packages、377 Cargo crates、主包 bytes=90,272,106、隔离包 bytes=90,271,920，严格 codesign/smoke/安装/清理通过。
- **第四轮监督结论**：R3-01/02/03 已关闭，无剩余 S0/S1，核心内部 V1.0 主流程验收通过；R4-01～R4-06 为后续非阻断 S2/S3 加固项。真实付费、正式复杂美术、Tauri 桌面人工验收仍未执行，开发方未自行关闭监督问题。
