# 第十一轮收尾批次 4 证据：自动绑骨校准与低把握拦截

- 历史状态：批次 4 初次自测时三项均待复验。后续监督独立复验：**R11-B4-01 通过并关闭；R11-B4-02、R11-B4-03 仍整改中/待监督独立复验，转入批次 4.1（见 `../round11_batch4_1/README.md`）**。
- 基线：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`，保留批次 0/0.1/1/2/2.1/3/3.1/3.2 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon；Blender 5.3.1；Godot 4.8；真实 Chrome CDP。没有调用收费 API、没有联网下载样本、没有安装 TRELLIS.2。
- 批次 3.2 已由监督方独立复验通过，`R11-B3-02` 关闭，真实测试资产治理批次 3 正式关闭；缺样类别与真实底账边界保持不变：**9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`**。

## 1. 修改文件与根因

| 区域 | 文件 | 根因与整改 |
|---|---|---|
| 校准/评估核心 | `backend/warfire_asset_studio/rig_calibration.py` | 原先没有可复跑的正侧标注、低把握评估和可撤销草稿。新增 `rig-calibration-v1` / `rig-prebind-gate-v1`，规范化 16 个关节标记（左右侧 × 8 关节），检查缺失、非法坐标、左右颠倒/重合、关节过近、越界、比例/长度/对称/镜像异常、低置信度、正侧视图未核对、复杂网格与预览选项过期；输出明确中文原因与唯一恢复入口。试行参考线只作 `provisional_reference_not_a_gate`。 |
| 绑定适配器 | `backend/warfire_asset_studio/blender_scripts/bind_template.py` | 原先直接自动拟合后绑定，低置信度只在最终解剖门禁失败，用户无法先修改标记。现在读取经服务端校验的校准标记，应用到肩/肘/腕/指尖与髋/膝/踝/脚尖，重新构造 rest 骨骼，并在绑前执行同一评估；未确认的低/歧义结果明确返回 `needs_prebind_confirmation`。 |
| 预览与轮廓 | `backend/warfire_asset_studio/blender_scripts/rig_calibration_preview.py` | 新增只读临时副本预览：接地/比例归一化、现有解剖拟合、置信度/误差、正侧双视图 JSON 数据和 64×64 三角栅格投影轮廓；不创建正式版本、不改原 GLB。 |
| 基准脚本 | `backend/warfire_asset_studio/rig_calibration_baseline.py`、`resources/rig_calibration_annotations.json` | 新增可复跑基准：9 个样本、真实夹具+用户只读副本+参数化测试夹具，输出 JSON/CSV/18 张正侧 SVG、逐关节 median/P95/worst 与同源差异；几何缩放单独标记且排除于体型多样性；生成的临时 GLB 只存在临时目录，不进入证据目录。 |
| 草稿持久化 | `backend/warfire_asset_studio/db.py` | DB schema 14 新增 `rig_calibration_drafts`，保存资产/版本、源 SHA/bytes、模板、自动/当前标记、probe、assessment、revision、确认/已核对视图；提供创建/查询/列表/更新。 |
| 权威入口 | `backend/warfire_asset_studio/pipeline.py`、`batch.py`、`api.py` | rig 作业只接受服务端草稿产生的标记/确认字段；裸 `calibration_markers`/`pre_bind_confirmed`/`views_reviewed`/`calibration_revision` 在 job 创建前返回 409 `prebind_calibration_draft_required`，pipeline 再做纵深剥离。校验草稿资产/版本/源 SHA/bytes/模板/revision/状态/确认，将草稿 ID、revision、标记与确认纳入 rig cache key 与产物/任务结果，失败无版本/指针/成功缓存。新增 5 个本地校准 API 路由。 |
| 前端 | `frontend/src/types.ts`、`views/RiggingView.vue` | 新增绑前校准对话框：正/背标注视图切换、正侧双视图真实轮廓与自动/当前标记叠加、朝向/模板/接地/尺寸、16×3 数值标记、步长、交换左右、重置、撤销/重做、实时保存队列、核对正/侧视图、显式人工确认、取消回预览、错误中文原因与恢复提示；确认前禁用绑定按钮。 |
| 回归 | `backend/tests/test_round11_batch4.py`、`tests/round11_batch4_calibration_ui.py` | 新增 8 项后端回归（含真实 Blender/Godot 正例、歧义负例、裸字段绕过负例）与真实 Chrome UI 回归。 |

## 2. 红→绿与新增负例

> 执行者在实现前没有单独保留实现前红测日志；为了提供可核验反证，本轮把同一新增测试文件放到 `HEAD=1d0cc46` 的临时快照运行，得到真实的实现前失败。修复后当前工作树同一组测试全部通过。

- 实现前反证（临时 HEAD 快照，无 `rig_calibration` 模块与新接口）：`red_against_baseline_head.log` → `FAILED (errors=1)`，`ImportError: cannot import name 'rig_calibration'`。
- 修复后定向回归：`targeted_round11_batch4.log` → **`Ran 8 tests in 22.129s — OK`**。
- 新回归覆盖：
  1. `missing_markers`、`left_right_conflict`、`left_right_overlap`/`overlapping_joints`、`marker_out_of_bounds`、NaN/非法坐标拒绝；
  2. 低置信度、手工修改未核对正侧视图、异常肩宽/比例需人工确认；确认后可继续，试行线超限不成为门禁；
  3. 真实 Blender `mannequin_static.glb` 临时副本：左右颠倒 409、未确认 409、确认后真实绑定发布 `v0002`，`calibration_markers_applied=true`，人工肘标记真实写入 rest record；源 GLB SHA 不变；
  4. 取消草稿 409 `prebind_calibration_cancelled`；改几何选项但未重新预览 409 `preview_options_stale`；无新 job/版本/指针；
  5. 裸 `calibration_markers`/`pre_bind_confirmed`/`views_reviewed`/`calibration_revision` 无有效草稿全部在 job 前 409，不创建 job；
  6. 真实 `incomplete_blob` 歧义负例：预览返回 blocked，包含 `missing_markers` 与 `ambiguous_geometry`，不创建 job/版本/指针；
  7. 正背标注朝向切换即时镜像并持久化，不重新运行 Blender、不使几何预览失效；
  8. 9 样本基准输出结构、分位数、同源差异、轮廓运行段、临时产物不落证据目录与 provisional 非门禁。

## 3. 校准基准实测（试行参考线未批准、非硬门禁）

运行命令：

```bash
export WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  -m warfire_asset_studio.rig_calibration_baseline \
    --repo-root "$PWD" \
    --output-dir docs/warfire_asset_studio/evidence/round11_batch4
```

实际结果：`RIG_CALIBRATION_BASELINE_OK`，9 样本、96 个关节误差点；总体 **median = 2.256171% 身高（0.040905 m）**，**P95 = 5.362349% 身高（0.106556 m）**，worst = 8.312811% 身高（0.128871 m，`short_broad_apose` / `hip.L`）。总体与全部关节的试行线状态均为 **`provisional_reference_not_a_gate`**，`approved=false`、`is_gate=false`、`hard_gate_applied=false`；即使实测值高于试行线，基准仍为 `status=measured`，没有因此失败、阻断或改阈值。

| 关节（每项 16 个左右侧观测） | median / 身高 | P95 / 身高 | worst / 身高 | 最坏样本·关节 |
|---|---:|---:|---:|---|
| 肩 shoulder | 1.3459% | 7.0606% | 7.0606% | `short_broad_apose` · `shoulder.L` |
| 肘 elbow | 1.8851% | 4.9974% | 4.9974% | `short_broad_apose` · `elbow.L` |
| 腕 wrist | 2.1553% | 5.3623% | 5.5142% | `sword_shield_white` · `wrist.R` |
| 髋 hip | 2.6200% | 8.3128% | 8.3128% | `short_broad_apose` · `hip.L` |
| 膝 knee | 2.1166% | 4.7235% | 4.7235% | `short_broad_apose` · `knee.L` |
| 踝 ankle | 2.9638% | 4.5193% | 4.5578% | `sword_shield_white` · `ankle.R` |

样本与体型口径：

- 真实独立几何/服装 3 套：`standard_mannequin_tpose_1.735m`（static/rig 同源）、`user_soldier_apose_1.988m`（texture/white 同源）、`user_sword_shield_apose_wider_outfit_1.988m`（texture/white 同源）；按 `body_type` 去重计数 3。
- 参数化测试夹具 2 套：`tall_slim_tpose`（2.074486 m 实测）、`short_broad_apose`（1.550264 m 实测）；明确标记 `generated_parametric_fixture_not_production_art`，不冒充正式美术。
- 几何缩放 1 套：`mannequin_scale_0.82`（1.422539 m），`geometry_scale_only=true`、`independent_body_type=false`、`count_in_quantiles=false`；**几何缩放不代替独立体型**，只验证尺度稳定性。
- 量化样本 8 个（包含同源 texture/white/static/rig 对照），96 个核心关节观测；`mannequin_rig` 与 `mannequin_static` 的预测标记最大差异 0 m（2754 vs 2754 顶点，几何/拓扑一致，属预期一致）。
- 同源差异：`soldier_textured` vs `soldier_white` 顶点 24,696 vs 77,455，最大差异 `hip.R` 0.054466 m（2.739669% 身高），置信度 0.919 vs 0.9065，两侧肘部算法模式均为 `piecewise_centerline_bend`；`sword_shield_textured` vs `sword_shield_white` 顶点 25,402 vs 87,148，最大差异 `elbow.L` 0.032695 m（1.644744% 身高），置信度 0.8651 vs 0.9369，算法模式记录为 `piecewise_centerline_bend` vs `anatomical_prior_from_mesh_span`。结论：差异与表面密度/细分、衣物外轮廓改变截面中心线和腕部半径谷值一致；衣摆/肩甲/袖口为待逐视图复核的候选来源，本统计不单独归因到某一部件。
- 口径文件：`rig_calibration_annotations.json` 记录坐标空间、欧氏距离/身高误差定义、正侧像素映射、各样本参考来源/测量方法与关节图；`rig_calibration_joint_errors.csv` 含每点预测/参考世界坐标、正侧像素、误差米/身高比与置信度；`front_side_views/*.svg` 显示真实 64×64 投影轮廓、预测点（红圆）与参考点（蓝叉）及连线。
- 轮廓方法：`triangle_raster_projection_v1` 为几何投影引导（front=x/z，side=y/z），不是美术渲染，不用于自动视觉验收。

## 4. 真实 Mac / Blender / Godot / Chrome

- 真实 Chrome 校准 UI：`chrome_calibration_ui.log` → **`ROUND11_BATCH4_CALIBRATION_UI_OK`**。真实临时副本 `mannequin_static.glb` + 真实后端 Blender 5.3.1 预览与 Blender+Godot 绑定：`v0001 → v0002`，无需重新预览即可切换正/背标注朝向（前端投影镜像并持久化），交换左右显示 `left_right_conflict`，撤销/重做恢复，取消回预览无 job/版本/指针，手工修改肘部标记后显示 `needs_confirmation` 与中文原因，未核对正侧视图/未勾选确认前按钮禁用，完成核对与确认后绑定通过；最终 manifest `pre_bind_calibration.status=confirmed`、`manual_markers_changed=true`、`user_confirmed=true`、`provisional_reference.is_gate=false`，0 browser error。
- UI 布局：1440×849 实际视口 1440×849，校准卡 1080×809，位于视口内，`overflow-y=auto`，无横向溢出，内部滚动到底可操作确认按钮；480×849 时卡 464×833，内部滚动、无横向溢出、底部按钮可滚动到达；浅色主题卡背景 `rgb(255,255,255)`、SVG 背景 `rgb(239,243,247)`。截图见 `screenshots/was_round11_batch4_*.png`。
- 真实 Mac 普通资产探针（保留既有 `ROUND11_BATCH2_REAL_PROBE_OK` 兼容）：**`ROUND11_BATCH2_REAL_PROBE_OK`**（Blender 5.3.1 + Godot 4.8，临时 workspace，六行/换剑/补盾重试/取消/中断/损坏缓存/换版；普通资产不误伤），日志 `real_mac_probe.log`、结果 `real_mac_probe.json`。
- 既有 Chrome 回归：**ROUND11_BATCH3_GOVERNANCE_UI_OK / ROUND11_BATCH2_PRECONDITION_UI_OK / UI_SMOKE_OK**（18 屏/0 browser error；真实绑定诊断治理、统一前置状态与普通绑定流程保持），日志 `existing_chrome_*.log`。
- 完整后端+前端回归：**Ran 286 tests in 698.486s — OK（0 skipped）**；既有 278 项全部保留 + 8 项 R11-B4 回归；`vue-tsc` 通过，Vite **108 modules / 1.16s**；完整日志 `full_tests.log`。

## 5. 只读原件与兼容/未验证边界

- `original_sha256.txt` 记录并复核：用户 `textured_mesh.glb` `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`、`white_mesh.glb` `22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`、`mannequin_static.glb` `907763b864b4e4220b2671b32eaafba38e73ea18be0c5c1cbb7c28d18144e25a`、`mannequin_rig.glb` `465e5fb09d6f90be73cf11f266720b36601cb140e098984e8558ea2f82b1373e`、资源底账 `aec0ef60e0f83fb70c7eadc92105584f26080b4ef19db347a1a21952086ec82a`；前后均一致。所有预览/绑定在临时 workspace 的副本上进行。
- 兼容：旧 18 骨 `standard_humanoid_18`、手工骨骼编辑、FK/IK、旧正例、历史 rig 缓存语义与既有 278 项测试保留；正常高把握自动标记可沿用既有“点击保存绑定”路径；低把握/歧义/异常必须确认。裸客户端校准字段不再能直接进入绑定；缓存键包含校准规则版本、草稿 revision、标记、确认与视图，旧无草稿结果不会被新的校准草稿误命中。
- 未验证/边界：试行参考线未获负责人/监督批准，未转为产品门禁；真实复杂美术（骑乘/战象/战车/机械）人工验收未做；没有调用收费 API、没有联网下载外部 Provider 权重/安装 TRELLIS.2；没有实机 Blender 4.3.2，正式环境仍为 macOS Apple Silicon + Blender 5.3.1 + Godot 4.8；未做长时大批量压测；ad-hoc `.app` 对外分发/Developer ID/公证暂缓；Tauri 原生窗口逐按钮人工体验由负责人后续测试。真实测试资产底账的 9 类缺样与来源/授权缺失仍是外部缺样阻塞，不因本批工作解除。
