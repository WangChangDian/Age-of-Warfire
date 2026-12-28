# Warfire Asset Studio · 开发反馈进度

> 本文件由开发执行方维护，不替代监督者目录 `.supervision/`，也不由开发方关闭监督问题。
> 最近更新：2026-12-27（**R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；R9-01～R9-05 整改中/待复验**；R8-03/R8-04 维持只保留第三方 4.3.2 审计记录、由环境矩阵阻断未验证版本；第七轮已关闭的 R6-01/R5-01 与其他已通过项保持关闭。第四轮“核心内部验收通过”仅历史时点结论）

## R9-02 用户反馈追加：中文骨骼标签与缩放跟随（2026-12-27，整改中 / 待复验）

- `threeBoneOverlay.ts` 改用既有 `boneLabel()` 中文映射，标签字体 27→36px、动态 Canvas 宽度与最高 2× DPR，并启用 `sizeAttenuation: true` 让 Sprite 随透视相机缩放；标签世界高度按模型半径自适应。
- `GlbViewer.vue` 增加选中骨标签的真实屏幕宽高诊断供回归使用，用户界面行为不变；保留标签显示/隐藏、选中/悬停显示、X-ray 与动画页骨骼叠加。
- 真实 Chrome `round9_bone_editor_ui.py` 通过：`右前臂` 标签默认 64.57×30.71px，滚轮放大后 84.33×40.11px，拉回恢复；既有骨骼拖动/撤销/自定义步进/视角旋转、1440/480/浅色、0 browser error 全保留。
- 前端 typecheck 与 Vite build（101 modules）通过；从当前源码重建 Release 并同步默认 `dist` 与可选 `~/Applications`，严格签名和 relocated smoke 通过。R9-02 仍为**整改中/待复验**；已按用户指令本地提交（未 push）、未改 `.supervision/`。

## R9-02 用户反馈追加：选中骨标签外置箭头与底部提示布局（2026-12-27，整改中 / 待复验）

- `threeBoneOverlay.ts` 增加选中骨 callout：基于当前相机和模型屏幕半径将标签放到模型外围，并在骨骼中点与标签边缘之间绘制 `ArrowHelper` 箭头；`GlbViewer.vue` 每帧在骨骼更新后重算，支持旋转、缩放与视口安全区限制。
- `RiggingView.vue` 将 `viewer-toolbar` 与 `weight-legend` 改为 `.rig-bottom-stack` 纵向排列，说明文字固定位于按钮下方，1440 与 480 宽度均不再遮挡按钮。
- 真实 Chrome `round9_bone_editor_ui.py` 通过：callout 横向距离 255.23px、箭头长 86.32px、滚动放大后仍可见且不越界；底部布局三组检查均 `below=true / overlap=false / buttonOverlap=0`；原有编辑/撤销/步进/旋转与 0 browser error 全部保留。前端 typecheck/build 与 Release/安装同步通过；状态仍为**整改中/待复验**。

## 第九轮监督整改（R9-01～R9-05，整改中 / 待复验）

- **范围与状态**：处理 `.supervision/ROUND9_REPORT.md` / `ROUND9_ISSUES.md` 中用户实测与产品要求 R9-01～R9-05；不回退第八轮修复。全部 R9 项保持**整改中/待监督独立复验**，不自行写“完成/关闭”；已按用户指令本地提交（未 push）、未修改 `.supervision/`、未调用收费 API/上传资产/安装 TRELLIS.2，用户原始 GLB 只读，所有实测只用临时 workspace/GLB 副本。
- **R9-01 自动解剖拟合与门禁**：新增 `blender_scripts/rig_fit.py`，`bind_template.py` 不再用包围盒+统一方向/固定模板长度绘制手臂。当前实现从网格横向截面轨道拟合肩、腕、指尖和髋、膝、踝、脚尖；按肩→指尖弦的正交截面半径最小值识别腕部，肘部以两段中心线回归增益/曲率证据判断真实弯曲，直臂才用实测肩腕跨度的人体比例先验；上臂、前臂、手、大小腿、脚各段独立取端点与长度。新增 `anatomical_fit` 报告与统一门禁：终端越界、关节中心线偏差、每骨段网格内比例、左右长度/镜像对称、置信度；失败返回 `needs_manual_rig_review`，不得发布。`pipeline.py` 将规则版本纳入 rig 缓存键并在 manifest/result 写入贴合度摘要；不改变 18 骨/0 未绑定/Top4/R8 逐片段门禁。`pipeline.py` 在自动权重失败时对体素代理 100/80/64/50/40 多尺度重试，仍强制 0 未绑定、Top4、归一化。实测 `textured_mesh.glb` 的肩/肘/腕由旧直线比例改为左右近似对称的实测关节，肘向近端回到真实肘区、腕收回到真实腕区、手末端在网格内；`mannequin_static`、`white_mesh` 与 3 个不同身高/比例/姿态的临时人形全部通过真实绑定和形变；单椭球低置信度输入在 Blender 报告 `needs_manual_rig_review`，API rig job failed 且仍只有 v0001、无 v0002/current pointer；真实 API textured rig 发布 v0002 并写 manifest `rig.anatomical_fit`，同参重跑命中新缓存不重复建版本。回归：`backend.tests.test_round9_anatomical_fit` 7 项。
- **R9-02 手动骨骼编辑与实体骨骼显示**：新增 `blender_scripts/bone_edit.py`、`bone_edit` job/API、候选人工确认路由；前端以 `threeBoneOverlay.ts` 八面体骨段+球形关节替换细线 `SkeletonHelper`，分色/X-ray/半透明/高亮/名称标签；`RiggingView` 提供射线拾取编辑、父子连接同步、镜像、撤销/重做/重置、候选保存与人工确认；`AnimationView` 增加显式骨骼叠加开关。编辑位置会真实重算/迁移权重并强制 0 未绑定/Top4/归一化误差≤1e-5，再跑全片段形变/时长/Godot 4.8；只产生 `state=candidate`，不覆盖原 GLB/历史版本/current pointer；GLB armature extras `was_bone_rest` 保存末骨全长供刷新回看。定向测试 `test_round9_bone_edit` 4 项（含用户 textured 临时副本 rig→bone_edit，原 SHA 不变）、旧后端 180 项与真实浏览器骨骼编辑 UI 均通过。按用户反馈完成两轮易用性优化：① 骨段半径因子 `0.028→0.022`、关节 `0.039→0.031`；② 撤销 X/Y/Z 轴选择，拖关节/骨段两端在相机屏幕平面自由移动，空白处左键拖动旋转视角、滚轮缩放；新增默认开启的“贴合模型”（按鼠标射线模型前后表面中点吸附进肢体内部，可关闭后自由调深度）；选中骨显示两端手柄（末端骨增加尾柄）；右侧坐标/长度拖动时实时刷新；新增 `BoneNumberField.vue` 自定义 ▲/▼ 单步按钮替代原生 number spinner，滚轮只滚动面板，实测单次点击只变一步、0.9 秒内不继续跑值。真实 CDP 拖关节/空白转视角/单步采样/撤销恢复、typecheck/Vite build（101 modules）、`ROUND9_BONE_EDITOR_UI_OK`、Release 重建/签名与 dist/可选安装更新均通过。
- **R9-03 / R9-04 设置页诊断与裁切**：`SettingsView.vue` 以统一 `reason_code` 映射工具环境页与模型服务页：`home_missing→未安装/未配置`、`manifest_missing→缺少工具清单`、`manifest_invalid→清单无效`、入口异常、仅真正 `weights_missing→缺少模型权重文件`、`license_missing→缺少许可信息`、`policy_blocked→本机禁用`；tooltip 明确权重是可选 UniRig checkpoint，不是动作库或 GLB 蒙皮权重。`.settings-body > * { flex: 0 0 auto }`、稳定滚动条槽、明确滚动条/footer 不遮末行，可选工具标题显示真实“共 3 项”，窄屏单列。真实后端 home_missing 与 9 个 reason fixture、1440×849/1024×768/820/480、浅色主题、键盘/滚轮滚动与 3 个配置按钮回归 `ROUND9_SETTINGS_UI_OK`（`tests/round9_settings_ui.py`），截图在 `build/warfire_asset_studio_ui/round9_settings/`。
- **R9-05 免安装 `.app` 交付**：`build_app.sh release` 在源包 `package_verify --smoke`+严格验签后，再复制到 `apps/warfire_asset_studio/dist/` 同盘 staging，二次验包/验签后原子发布固定 `dist/Warfire Asset Studio.app`，不新增 zip/dmg；`dist/` 被 `.gitignore` 忽略。README/PACKAGING 将“直接双击默认 `.app`”置顶，`install_app.sh` 仅作可选安装/升级/回滚，明确数据目录 `~/Library/Application Support/Warfire Asset Studio/workspace`、App 本体只读、quarantine/Gatekeeper 与开发者 ID/公证边界。最终已从 R9 工作树重建：`files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`、Tauri 85.27 MiB、dist 92M；dist 与可选安装副本严格 `codesign`/`package_verify --smoke` 通过，源码→Release→已安装后端 **33/33** 同步；复制到临时 Downloads 后 `open -na` 实际启动，主/后端进程均来自临时 `.app`，后端监听 `127.0.0.1:52495`，`/api/health={"ok":true,"version":"1.0.0-p1","paid_cloud_enabled":false}`，清理后 `found=0/residual=0`。证据见 `TEST_RESULTS.md` 与 `PACKAGING.md`。
- **R9 定向实测**：`test_round9_anatomical_fit` 7/7、`test_round9_bone_edit` 4/4、`test_round9_portable_app_delivery` 4/4；真实浏览器 `round9_settings_ui.py`、`round9_bone_editor_ui.py` 均 OK（1440×900/480×800、浅色、0 浏览器 error）；旧 180 项回归 `Ran 180 tests in 734.615s OK`；包含新增 15 项的完整 discover **`Ran 195 tests in 656.502s — OK`**（无 FAIL/ERROR/skipped），含真实 Blender 5.3.1/Godot 4.8 渲染/骑乘/双车/轮轴/姿态与用户两份 GLB。
- **未验证项/残余风险**：自动拟合/权重迁移对极端拓扑、强遮挡服装、强烈非对称姿态仍可能失败并转人工；3 个参数化人形不替代正式复杂美术 GLB。glTF 2.0 不存 Blender 编辑骨尾长度，标准多骨重导入会按父骨长度推断叶骨末端；本实现保持 18 骨、在源 `.blend`/`bind_report`/`was_bone_rest` 中保存并门禁真实手脚末端（textured `max_terminal_outside_m=0.001487m`、`min_segment_inside_ratio=0.9512`），未增加额外非变形 tip helper；若监督以重导入推断尾端作为唯一外部口径，需要确认是否允许 helper 骨。真实 Blender 4.3.2 未实机；未做收费 API/长时大批量压测；对外 Developer ID/公证暂缓。

## 第八轮监督整改（历史记录；第九轮监督复验已确认 R8-01/R8-02/R8-05/R8-06 关闭）

- **范围与状态（历史）**：R8 当轮处理 `.supervision/ROUND8_REPORT.md` / `ROUND8_ISSUES.md` 的 R8-01、R8-02、R8-05、R8-06；R8-03/R8-04 仅保留第三方 Linux 4.3.2 审计记录，不开发兼容。第九轮监督复验已确认 **R8-01/R8-02/R8-05/R8-06 独立复验通过并关闭**；以下为当轮整改历史。
- **R8-01/R8-02 实现**：`godot_verify.py` 改为对 Godot 实际加载的全部片段逐段真实采样，声明清单与加载集合缺失/额外/重名/改名歧义阻断，`expected_action` 仅作专项断言；删除 `deformation_exempt` 名称豁免，按实际证据分类 `skinned_deformation`/`pure_root_motion`/`rigid_articulated_motion`/`zero_motion`，`rule_version=godot-animation-coverage-v2`；`pipeline.py` 在 rig/equip/actions/weight_edit/mesh_repair 全路径传完整最终动作清单与时长基线，失败不入版本/指针/成功缓存，`TOOLCHAIN_SIGNATURE` r6→r7，manifest/cache 复用需规则版本与全覆盖证据。
- **R8-05 实现**：`apply_actions.py` 保留导入动作的 QUATERNION 曲线/骨骼模式并显式重采样到统一导出 fps（12fps，保持秒时长），新建动作写 QUATERNION F-curve，导出前逐动作校验时长/运动/无 Euler 曲线；`apply_equipment.py` 保留/恢复导入旋转模式。真实 Blender 5.3.1：原始 `mannequin_rig` + idle 后 `elbow_test` 仍 1.0s/真实形变（0.286036m），idle 1.0s/0.035610m；两个好片段 + idle 三段全通过；坏保留片段 batch 失败且无新版本/pointer/cache；旧 r6 坏 v0003 不命中并生成正确 v0004。
- **R8-06 实现**：`environment.py` 引入显式 `BLENDER_VERIFIED_MATRIX=((5,3,1,"Darwin","arm64"),)`、`blender_version_supported()`、`require_verified_blender_runtime()`；真实 5.3.1 仍 ready/offline_ready，4.3.2/4.4/5.2/5.3.0/5.3.2/5.4 等未登记版本 blocked/unverified 且不跑能力探针/不启动 Blender 任务；`pipeline.execute_job` 对 Blender 依赖任务启动前 fail-fast；`docs/ENVIRONMENT.md` 登记矩阵与未来升级流程。
- **实测（修复前→修复后）**：R8-01/02 新回归修复前 `Ran 10 tests in 91.688s FAILED (failures=21)`，R8-05 修复前 `Ran 3 tests in 24.764s FAILED (failures=3)`、旧 r6 缓存回归在 r8 快照 `FAILED (failures=3)`，R8-06 修复前 `FAILED (failures=2, errors=1)`；修复后 R8 全部新测试 `Ran 21 tests in 173.117s OK`。复制监督探针到 `/tmp` 复跑：`r8_independent_probe.py` 所有坏输入 failed/无 pointer、two_good 两段均检查、true pure root 与 legal rigid wheel passed；`r8_mannequin_single_preserve_batch_probe.py` elbow_test 1.0s/0.286m + idle 1.0s/0.0356m 全检查；`r8_mannequin_two_good_batch_probe.py` 三段全过；`r8_mannequin_batch_probe.py`/`r8_mannequin_independent_probe.py` 坏保留片段 rig failed；原 `check8.py` 五类反例全部 failed；`r8_environment_policy_probe.py` 仅真实 5.3.1 ready、其他模拟版本全部 blocked。
- **历史资产清单**：`history_inventory.py` 只读扫描真实旧 workspace，输出 `/tmp/was_r8_history_inventory.json`：1 资产 `textured_mesh`、3 版本、2 个派生版本 v0002/v0003 均需人工复检（`legacy_or_missing_animation_rule_version`、`animation_coverage_incomplete`）；DB SHA 前后不变、未产生 WAL/SHM；清单见 `docs/warfire_asset_studio/ROUND8_HISTORY_RECHECK.md`。不自动删除/覆盖/宣称修复历史版本。
- **完整后端回归**：`Ran 180 tests in 490.653s — OK`（旧 159 项全部保留 + R8 新增 21 项；无 FAIL/ERROR/skipped；`/tmp/was_r8_backend_full.log`）；用户 `textured_mesh.glb`/`white_mesh.glb` 临时副本真实 rig 均 passed v0002，输出 SHA 与第七轮一致（`/tmp/was_r8_dev_user_outputs.log`）。
- **内部包内部自测构建（不替代监督复验）**：当前工作树 `build_app.sh release` → `WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`、`WAS_RELOCATED_SMOKE_OK`、Tauri 85.16 MiB/92M、严格签名；安装副本 `package_verify --smoke` 通过；源码/Release/安装包后端 31/31 一致；新包 App PID 58960/内置后端 58966（`127.0.0.1:52784`）`/api/health` ok=true。
- **保留边界**：未实跑真实 Blender 4.3.2；未调用收费 API/长时大批量压测；旧动作显式重采样至 12fps 后形变统计与原 24fps 采样有约 0.253→0.286m 差异（非零且通过既定阈值）；未改前端。等待监督方独立复验。

## 第六轮监督整改：R6-01（R5-01 残余，S1，已独立复验通过 / 关闭）

- **当前状态**：监督方第七轮独立复验（`.supervision/ROUND7_REPORT.md`、`HANDOFF_ROUND7.md`）确认 **R6-01 独立复验通过并关闭，R5-01 一并关闭**；本轮未发现新的未关闭缺陷。原两个畸形变体与额外边界变体（全零额外组、仅第 2 组、脱离 skin）均检查失败、导入 400、assets/versions/jobs/pointer 均 0；159 项后端回归、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB、13/13 真实浏览器 UI、前端构建与源码同步全部通过。未修改 `.supervision/`，未调用收费 API/上传资产/安装 TRELLIS.2，原始 GLB 只读。
- **方案与实现**：采用监督建议的方案 A，显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）额外影响集，不静默忽略。`glb_inspect.py` 新增多组解析与完整诊断（成对/类型/数量/有限值/0..1/跨组归一化/重复非零关节/绑定 skin 局部索引），额外组存在即 `multiple_skin_influence_sets_unsupported`，`has_skin=false`、`rig_ok=false`、`skinned_primitive_count=0`，`rig.rule_version=skin-binding-v3`，并报告 `influence_set_count/unsupported_influence_set_count/duplicate_joint_references`。`pipeline.py` 将 `TOOLCHAIN_SIGNATURE` 提升为 `was-p2-blender53-godot48-r6`，让旧 r5 派生缓存定向失效；源检查、产物检查、复用/缓存入口共用 `inspect_glb` 规则。
- **回归与实测**：新增 `backend/tests/test_round6_skin_sets.py` 8 项回归；修复前 `Ran 5 tests ... FAILED (failures=12)`，修复后 `Ran 8 tests in 1.483s ... OK`。复制监督探针到 `/tmp` 复跑（不改 `.supervision/`）：`duplicate_weight_sum_2` 与 `invalid_joint_index_in_set_1` 均 `inspect.ok=false`、`has_skin=false`、导入 HTTP 400、`unexpected_acceptance=false`；后者 `invalid_joint_references=4089` 且报 `JOINTS_1[0]=255`。
- **完整回归与兼容**：完整后端 **159/159 OK（300.746s）**（原 151 项全部保留 + R6 8 项；含真实 Blender 5.3.1/Godot 4.8 正例与旧 `blender_rig/mannequin_rig/static`、用户 `textured_mesh.glb/white_mesh.glb` 流程）；阈值未降低；`round5_export_ui_regression.py` 真实 Chrome UI **13/13 PASS**（`ROUND5_EXPORT_UI_OK`）。
- **本地提交与提交后重建**：提交 `29f25cb57b415f098af7a38701678ff675f88b58`（49 文件：40 修改 + 9 新增；不含 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物及负责人交接包改动；未 push）。提交后 `build_app.sh release` → 前端 `vue-tsc --noEmit && vite build` built in 1.01s、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid；`install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；`package_source_sync.py` → 工作树/Release/安装包后端 **30/30** 一致；安装副本 `package_verify --smoke` 通过。
- **新包启动**：启动前确认无旧 WAS 后端/预览端口占用；新包进程来自 `~/Applications/Warfire Asset Studio.app`（PID 69033），内置后端 PID 69047 监听 `127.0.0.1:59885`，`/api/health` 返回 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`；旧仓库 Release 进程无残留。
- **未验证/残余**：未实跑真实 Blender 4.3.2 跨版本、正式复杂 GLB/人工美术审核、付费 Provider；方案 A 拒绝数值合法的多组蒙皮（如需完整支持另立方案 B）；未追溯清理旧工作区历史坏版本。
- **复验与关闭状态**：**独立复验通过 / 关闭**（R6-01 与 R5-01 均已关闭，依据监督方第七轮独立复验报告；开发方不再等待关闭）。

## 第五轮监督整改（2026-12-26 开发自测历史；R5-01 残余转入第六轮）

> 状态口径：以下为第五轮当轮开发方自测历史记录。监督方第六轮独立复验（`.supervision/ROUND6_ISSUES.md`）确认 R5-02～R5-08、R5-10、R5-11 及 R4-01～R4-05 通过；R5-01 后由第七轮独立复验（`.supervision/ROUND7_REPORT.md`）随残余 R6-01 一并关闭；R5-09 本机路径通过、真实 4.3.2 跨版本实机未验证；R4-06 对外分发/公证/正式许可合规按任务范围暂缓。

- **最终开发自测快照（仅待监督复验）**：当前工作树完整后端 **151/151 OK（377.013s）**；前端 typecheck/Vite build、Rust 8/8、安装器19/19+7/7、SBOM内部安全46 checks、P0完整性/形变、R5渲染17/17、P5真实Blender/Godot、真实贴图人形绑定/发布、导出UI13/13、生命周期UI6/6、a11y、generation回归、真实128px `UI_SMOKE_OK`（18图/0错误）均通过。最终 Release/安装包已重建：`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90274433`，严格签名与搬迁启动通过；源码/Release/安装包后端30/30哈希一致。所有问题仍为 OPEN/待监督独立复验，未 commit/push。
- **P0 蒙皮/形变/UV/白模**：`glb_inspect.py` 改为逐节点→mesh→primitive→绑定 skin 的局部关节校验，JOINTS/WEIGHTS 成对、类型/数量/有限值/0..1/归一化全部检查；`godot_verify.py` 使用真实 Godot CPU 蒙皮采样 17 帧，区分真实形变、纯根运动与命名刚性动作，拒绝 `all_root` 零形变。纹理材质经 `texCoord`/`KHR_texture_transform` 解析所需 UV，支持 glTF 默认/常量材质白模；3 边界/3 退化以警告保留修复入口。TOOLCHAIN/RENDER 算法版本已提升，旧派生/渲染缓存定向失效。
- **R5-04 循环语义**：`resolve_render_action_profile` 为 API/任务/manifest/缓存/Godot 提供同一 effective loop；attack/draw_weapon 非循环含末帧，idle/walk 循环，未知动作必须显式选择，相反覆盖被阻断；前端默认继承并由真实 UI 回归覆盖。
- **R5-05～R5-07 导出**：`effectiveOutputs` 统一 GLB/图集/遮罩，图集关闭时清除遮罩；异步导出绑定本次 render/job/请求快照并校验详情、尺寸、profile、SHA，刷新失败停止且不沿用旧结果；本轮 Godot 交付采用“仅散件”诚实边界，移除虚假完整包/验收配置提示。
- **R5-08 + R4-01/03**：缓存命中在写时复制到本次 render 专属目录并改写 manifest/report 归属，编辑 B 不改 A；MaskEdit 校验 action/version，render 文件读接口校验 hash；时间轴 PUT 在统一锁内 CAS，回滚不覆盖并发成功；目录交换 journal/崩溃恢复；逐帧 beauty/mask hash/bytes/尺寸全量校验；首次渲染写 events SHA，缓存命中校验 events/report 身份、内容、hash 与模板/音效依赖指纹。
- **R5-10 + R5-09**：`bind_template.py` 对分离壳体/贴图 A-pose 人形拟合并回退体素代理权重，再 Data Transfer 回原网格；真实 `textured_mesh.glb` 临时副本实测 24,696 顶点全部绑定、0 未绑定、Top-4、最大和误差 `4.84e-08`、右肘位移 `0.48788m`、Godot 角度差 `65.0°` 并发布 manifest/版本/指针，原 SHA 不变。Action slot 使用 `getattr` 兼容旧版，Blender ≥4.3 与真实能力探针门禁；本机只有 5.3.1，4.3 实际二进制运行未测。
- **R5-11**：用户 `white_mesh.glb` 原文件只读，检查为 warn（3 边界/3 退化）而非 clean，不再因 materials=0 被 400 拒绝，可进入绑定/修复；带纹理正式门禁不回退。
- **R4-02**：安装器在 staging 复制/签名/校验全部成功后才停止旧后端；journal/临时名恢复 `.previous` 轮换与 SIGKILL 窗口，19 项故障注入通过，旧 7/7 保持。
- **R4-04 / P5**：`db.activate_version` 拒绝 aborted/非 pointer_written outbox 并做 expected_latest CAS；无 pointer_written 证据的中断发布不自动激活；P5 逐滚动动作轮轴验证、pose 0.5°精确采样、profile 快照 hash 与失败/恢复单事务收口，真实 Blender/Godot 回归通过；多 skin 组合逐节点校验正例保持通过。
- **R4-05 前端**：loadGroups 可判别失败阻断成功 toast，patch 每 group 序号与失败回滚，Batch/Animation await 后 active/epoch 守卫，Rigging onActivated/onDeactivated 快捷键配对，真浏览器慢响应/失败注入/多标签回归待本轮最终记录。
- **R4-06 内部安全（外部分发暂缓）**：SPDX token 级 NOASSERTION/NONE 阻断、Python/npm/Cargo 元数据证据、主机绝对路径/失效 shebang 清理与 verifier 门禁保持/增强；未做 Developer ID、公证、Gatekeeper、外部分发法律审查，仍仅本机内部使用。

## 当前阶段（核心内部验收已通过；后续按 R4-01～R4-06 做非阻断生产加固）

- **监督状态（第四轮，2026-12-26 16:59 冻结）**：`.supervision/ROUND4_REPORT.md` 确认监督者独立复验判定 **本机内部 V1.0 主流程验收通过、未发现剩余 S0/S1**；R3-01、R3-02、R3-03 已由监督方独立复验关闭。`ROUND4_ISSUES.md` 中 R4-01～R4-06 为非阻断 S2/S3 加固项，当前未宣称已修复。真实付费、正式复杂美术等边界仍未测。开发方未修改 `.supervision/`；本次交付已本地提交、尚未 push。
- **第三轮交付时点记录（历史）**：R3-01～R3-13 的代码整改、隔离副本 100/100 与交付包哈希证据如下；其中三个 S1 后来由第四轮独立复验关闭。
- **R3-01 交付一致性**：最终所有代码修改后重新执行 `build_app.sh release` 与 `install_app.sh`；工作树后端 30 个文件与 Release `.app`、`~/Applications/Warfire Asset Studio.app` **逐文件 SHA-256 全部一致**（`generation.py` 为 `402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`）。
- **R3-02 安装回滚**：`install_app.sh` 的 rollback/trap 仅在已备份时移动/恢复旧 App；`ditto`/staging `codesign`/staging `package_verify` 失败绝不触碰旧 App，替换后 rename/最终 `codesign`/最终 `package_verify` 失败恢复旧版；7 个故障注入用例全过。
- **R3-03 渲染缓存**：缓存命中前校验 record 状态、manifest schema/source/action/profile/quality/godot、atlas/mask/frames/events/sounds/files 路径边界/存在/SHA-256/bytes 与帧完整性；篡改后淘汰旧缓存并重渲染。
- **R3-04 P3 编辑**：时间轴修改后重跑真实 Godot 事件/音频验收；遮罩编辑先 staging 重建/质量校验/Godot，再目录原子替换，失败保留原产物并写 `edit_audit.jsonl`；时间轴/遮罩共用可重入 `render_edit_lock`。
- **R3-05 P5 骑乘**：pose 枚举校验并实际写入动画；vehicle/chariot 在 profile 注册和组合阶段均禁止空 wheels；轮轴验证轴向量/方向/滚动比/左右同步/同动作；组合创建/发布与 job 事务化。
- **R3-06 P6 上传竞态**：Generation 上传/分组以 staging 计数与 `data-upload-busy`/`data-generation-ready`/`data-operation-state` 等可观察完成态更新；p6 测试等待 `footman` 2 refs + 空闲态，隔离副本连续 4/4 通过。
- **R3-07 发布并发**：per-asset 可重入文件锁 + pointer CAS；`_write_json` 唯一临时文件 + 文件/目录 fsync；aborted outbox 禁止重启自动发布；并发交错与两次 reconcile 回归通过。
- **R3-08 Action 缓存**：查缓存前计算并纳入 `manual_ids`、`source_actions` 与 `source_action_metadata`，缓存命中前校验 manifest 的动作保护逻辑。
- **R3-09 外部装备/Manifest/glTF**：外部装备显式新 `glb_path` 不继承旧 hash，旧 `id` 别名保留持久化依赖；派生 manifest 强制 `version`/`asset_id`/`operation`/`inspection.rig`/顶层 `rig.bones`/`files[].bytes` 类型与 `assembly`↔`files` 交叉校验；glTF 扩展索引（textures 扩展、Draco、materials_variants、GPU instancing、lights）全量校验，损坏统一映射为 `manifest_corrupt`。
- **R3-10 模板音效**：`/api/sounds`、timeline sound library、渲染打包统一 `db.sync_template_library`；渲染音效复用 `_build_sound_entries`，缺失/未知/非法音效硬失败。
- **R3-11 Cargo SBOM**：`cargo fetch --locked` 补齐锁定缓存；377/377 Cargo crate 均有有效许可声明（生成 613 个许可文件与 36 个 metadata 记录）；SBOM 共 514 包，Cargo 包无 `NOASSERTION`；`package_verify.py` 对 Cargo NOASSERTION、空 `licenses/rust` 或缺失 crate 许可阻断。
- **R3-12 前端生命周期/竞态**：关闭标签精确 prune KeepAlive 实例与 bitmap/undo/audio/object URL；TeamColor saving 禁 Undo/Redo 且保存不覆盖撤销；Generation providers/groups 初始化与拆并锁定；Tasks/Animation await 后续体 active/epoch 守卫；GlbViewer 空 URL 停 RAF；Compare 键盘切窗；移动抽屉 inert/焦点、48dp、Toast 焦点恢复、TeamColor modal Ctrl+Z 排除、Settings recheck 失败不再报刷新成功。
- **R3-13 子进程环境**：`subprocess_env.py` extra 过滤统一拒绝 `*_KEY`/`*_TOKEN`/`VITE_*`（含 `FAL_KEY`）。
- **S3/文档同步**：进度文档原先写 85 项、监督复验时 discover 为 86 项，本批新增 Round3 回归后当前隔离副本实际为 **100/100**；同步 85.16 MiB/92M 最终包、Cargo 许可、P3/P5/发布/缓存语义与未执行边界，不把监督问题写成已完成。

## 第三轮最终隔离复验（2026-12-26）

隔离副本：`/tmp/was_round3_isolated_20261226_a`（从当前工作树复制 apps/WarfireAssetStudio/tools/docs，排除 `.git/node_modules/target/.venv/build/game/art_assets`；副本内新建 CPython 3.13.16 venv、安装 requirements.lock、在 frontend 目录 `npm ci`）。

| 门禁 | 真实结果 |
|---|---|
| 后端全量 unittest | **100/100 OK（198.737s）**；含 P1 9、P2 7、P3 6、P4 12、P5 11、P6 4、Round2 13、Round3 8 等 |
| 前端 typecheck + build | **PASS**（Vite built in **962ms**；仅既有 GlbViewer 690KB chunk 警告） |
| Rust/Tauri | **8/8 PASS** |
| 监督探针 | **9/9 PASS**（旧 8 个 + `round3_render_cache_bypass_probe.py`） |
| Cargo SBOM 许可 | `package_sbom_licenses.py` **16/16 PASS**：resolved=377/377、missing=0；构建生成 377 crate、613 个许可文件与 36 个 metadata 记录；SBOM 514 包 |
| 安装回滚故障注入 | `package_install_rollback.py` **7/7 PASS**：ditto/staging codesign/staging verify/rename/final codesign/final verify 均保留旧 App；成功安装保留 `.previous`、无 staging |
| UI smoke | **UI_SMOKE_OK**：18 张截图，0 浏览器错误 |
| frontend remediation | **FRONTEND_REMEDIATION_UI_OK**：480px 13 路由；pre-reload 渲染循环 93/93、最终 0、音频 1/1、blob 3 活跃、disposedModels=35、compare_perf_paused_keyboard=true、0 错误 |
| Generation 专项 | **GENERATION_UI_REGRESSION_OK**：5 张截图、providers/groups 初始化门禁、上传无部分组、拆并锁绕过拒绝、0 错误 |
| P6 remediation ×4 | **4/4 PASS**：每次全新临时 workspace/chrome profile，各 6 张截图、0 错误；`footman` 均为 2 refs，`footman 拆分` 最终 0 refs |
| a11y | **A11Y_UI_OK**：浅/深语义对比、焦点/inert、快捷键、Toast 焦点恢复、移动抽屉 48dp、Compare 键盘、Tasks/ARIA 全通过，0 错误 |
| memory probe | **MEMORY_PROBE_OK**：5 标签×20；堆 +313,072 B（max 316,204）；Chrome RSS 1163.72→1168.03 MB、后端 67.14→67.16 MB；切换平均 12.71ms/max 22.06ms；RAF 65/65 最终 0；blob 5/5；0 错误 |
| performance probe | **PASS**：startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 15.363s、compose 3.397s、峰值 RSS 80.6MB |
| 隔离副本 Release | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM packages、377 Cargo crates；bytes=90,271,920；严格 `codesign`、`WAS_RELOCATED_SMOKE_OK`、安装副本验签全部通过 |
| 主工作区 Release/安装 | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM、377 Cargo crates；bytes=90,272,106；严格 codesign、迁移启动、`~/Applications` 安装与安装副本验签均通过，保留 `.previous` |
| R3-01 源码/包哈希 | `tests/package_source_sync.py` 自测 4/4；主工作区与隔离副本均为 **30/30 全匹配**（工作树 ↔ Release `.app` ↔ 安装 App），missing/extra/mismatch 均为空；`generation.py` SHA-256 `402dd04d…d3888e5` |
| 主工作区最终复核 | 当前工作树 `scripts/run_tests.sh` → **100/100 OK（201.097s）** + 前端 build 953ms；同参数监督探针 **9/9 PASS**；源码同步自测 4/4 且主/隔离均 30/30 | 开发方复核记录；监督者第四轮独立复验确认核心通过，R4 S2/S3 另行加固 |
| 进程/端口清理 | `package_cleanup.py --all --verify-none` → found=0/residual=0；目标端口与 PPID=1 Python 无残留 |

## 仍未执行 / 待验收（不得写作已完成）

1. 监督者第四轮已确认核心内部验收通过并关闭 R3-01/02/03；R4-01～R4-06 作为非阻断 S2/S3 生产级加固项留待后续。
2. 真实 Ark/fal 付费单件调用（仅离线契约、模拟传输与闸门；开发/自动测试未发出真实计费请求）。
3. 真实复杂资产（四足/骑乘/战象/战车/机械正式 GLB）与人工美术审核；样例 `formal_gameplay_asset=false`。
4. Tauri 原生桌面窗口人工逐项体验与安装版 GUI 人工验收。
5. 长时间内存浸泡、Retina 2× 全页压力与 GPU 独立显存测量。
