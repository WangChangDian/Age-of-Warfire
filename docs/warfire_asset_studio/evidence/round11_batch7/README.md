# 第十一轮收尾批次 7 证据：骑乘/战车 Mac 复现、组合语义与终态边界

- 状态：**批次 7 的 R11-B7-01、R11-B7-02、R11-B7-03 均为“整改中 / 待监督独立复验”**。批次 6（含 6.2 的 R11-B6-01/B6-02/B6-03）已由监督独立复验关闭；批次 7 不自行关闭，也不进入批次 8。
- 基线：worktree `/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`，分支 `was-final-audit-batch0`，HEAD `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；保留批次 0～6.2 全部未提交改动。未 commit/push、未修改 `.supervision/`、未修改用户原始 GLB、未改写历史 `final-review/*`。
- 正式环境：macOS Apple Silicon（arm64）、Blender 5.3.1、Godot 4.8；默认 TMPDIR 的完整回归通过。
- 状态边界：本目录中的四足/战象/战车与 mannequin 均为 catalog 明确标记的 `development_fixture` 行为夹具，不是正式授权马/象/车美术样本；真实测试资产底账仍为 **9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`**。

## 1. R11-B7-01：Mac 正式基线独立复现与归因

在 Mac arm64 + Blender 5.3.1 + Godot 4.8、隔离 workspace 中单独执行 GPT Linux 审计报告列出的 3 条骑乘非环境错误：

| 测试 | 命令（backend 目录，PYTHONPATH=backend） | Mac 结果 | 日志 |
|---|---|---|---|
| `test_p5_mounts.P5MountTests.test_real_action_copy_root_motion_evaluator` | `.venv/bin/python -m unittest tests.test_p5_mounts.P5MountTests.test_real_action_copy_root_motion_evaluator -v` | **OK，1 test / 5.527s** | `repro_b7_01_action_copy.log` |
| `test_round5_mounts.Round5MountTests.test_real_blender_compose_rejects_bad_second_rolling_action` | `.venv/bin/python -m unittest tests.test_round5_mounts.Round5MountTests.test_real_blender_compose_rejects_bad_second_rolling_action -v` | **OK，1 test / 2.361s** | `repro_b7_01_blender_second_rolling.log` |
| `test_round5_mounts.Round5MountTests.test_real_godot_rejects_pose_error_and_bad_second_rolling_action` | `.venv/bin/python -m unittest tests.test_round5_mounts.Round5MountTests.test_real_godot_rejects_pose_error_and_bad_second_rolling_action -v` | **OK，1 test / 13.045s** | `repro_b7_01_godot_second_rolling.log` |

**归因**：3 条在 Mac 正式基线全部通过；Linux 审计中“未生成骑手根位移中间文件”和 `elbow_test` 被导入为 `elbow_test_ProbeSkeleton` 未在 Mac 5.3.1/Godot 4.8 复现，归类为 **Linux 环境/夹具差异，Mac 未复现**。未为 Linux/Blender 4.3.2/Godot 4.7.2 增加兼容分支；动作仍保持精确来源核对（`elbow_test_ProbeSkeleton` 在本轮负例中被拒绝，见第 2 节）。

## 2. R11-B7-02：真实组合语义、终态边界与回归

### 2.1 已有覆盖与本轮补齐

- 既有真实工具覆盖：`test_p5_mounts.py` 11/11（本机实跑 **55.103s OK**，`green_b7_p5_mounts.log`）覆盖马单座、象/车双座、第三人 `max_two_riders`/第二人 `mount_full`、座位姿态、根运动抑制、无重复根运动、`elbow_test` 动作复制和 `source_archive_action` 来源、Godot 多骨架/逐 Rider 动作/轮轴证据；`test_round5_mounts.py` 8/8（**17.381s OK**，`green_b7_round5_mounts.log`）覆盖轮轴轴/方向/比例/同步/动作键反例、Blender 第二滚动动作拒绝、Godot 姿态误差和坏第二滚动动作拒绝、profile 快照冻结、原子失败恢复。
- **本轮发现并修复的真实终态缺口**：真实组合战车产物导入为新资产后，之前可再次作为 rider（`200`，进入 draft）或注册 mount profile 并创建 compose job（`200`，Blender 才以缺失 `chassis` 失败）。根因是 `mounts.validate_combination` / `_upsert_profile` 只检查 joint 名称和 seat/wheel 配置，没有按 inspector 的 `terminal_multi_skin_assembly` 终态策略拦截。
  - `mounts.py` 新增 `_terminal_composed_asset` / `_assert_not_terminal_composed`：manifest inspection 带 `terminal_multi_skin_assembly` 时直接判定；旧 manifest 缺字段时重新 `inspect_glb` 实际 GLB，不盲信缓存。
  - `_upsert_profile` 对存在版本的资产先拦截终态；同时保留历史“无版本资产可先登记轮轴 profile”的既有 API 行为（仅跳过 `missing_version`，后续组合仍要求真实版本）。`validate_combination` 对 mount 与每个 rider 都再次拦截，覆盖旧 workspace 已有 profile 的纵深路径；`list_catalog` 不再把终态组合作为可选 mount/rider 提供。
  - 真实组合副本回归：rig/equip/actions 全部 409 `terminal_multi_armature`；注册 profile 409；作为 rider 组合 409；遗留 profile 行作为 mount 组合 409；**jobs / versions / combinations / files 全部不变**。证据见 `mount_probe.json` 的 `terminal_boundary` 与 `green_b7_after_full_fix.log`。

### 2.2 根运动、整体转向同步与轮轴

- `validate_combination` 现在强制 `turn_sync=true`，客户端传 `turn_sync=false` 返回 **400 `turn_sync_required`**；`MountsView.vue` 将“整体转向同步”显示为强制状态，不再提供可关闭的错误语义。
- `compose_mount.py` 与 `godot_mount_verify.py` 在真实采样中同时采集每个 rider 的 `hips` 世界旋转，并与座位 marker 的世界旋转按**世界空间增量**比较（避免不同静态骨局部轴造成误报）；容差 `SEAT_ROTATION_SYNC_TOLERANCE_DEG=1.0°`。报告新增 `seat_verification.seats.*.max_travel_rotation_deg`、`hips_rotation_follow_error_deg`，Godot `seat_action_checks` 新增 `rotation_follow_error_deg` / `rotation_travel_deg`；Godot 的 seat summary 按峰值行程而非首尾位移选择最大行程动作，保证真实转向/根位移动作进入摘要证据。
- 临时从 `chariot.glb` 派生（只在 temp workspace 中，原夹具 SHA 不变）的战车动作 `chariot_roll` 注入真实根位移与 **45° yaw**，真实 Blender 5.3.1 + Godot 4.8 结果：
  - `mount_probe.json`：seat 最大位移 **0.6374359m**、seat 最大转向 **44.99998°**、hips 位置跟随误差 **0.0（7 位报告精度）**、转向跟随误差 **1.73e-05°**；
  - Godot `seat_verification.clip = chariot_roll`，两座位 `max_travel_rotation_deg > 44°`、`hips_rotation_follow_error_deg <= 1°`；
  - 骑手 `root_motion_suppressed=true`、`duplicate_root_motion=false`、`root_motion_channels=0`、每个动作残留根通道 0、`root_motion_channels_removed` 记录真实移除数；
  - 轮轴 `wheel_L=359.99848°`、`wheel_R=359.99917°`，轴一致、方向一致、左右同步、滚动比与同步误差均通过；轮轴反例继续由 `test_round5_mounts.py` / `test_p5_mounts.py` 的真实 Blender/Godot 变异测试拒绝。
- 已保留的独立反例：错动作名 `elbow_test_ProbeSkeleton` → **409 `rider_action_unavailable`**（不模糊匹配）；非法姿态 → **400 `invalid_rider_pose`**；`turn_sync=false` → **400 `turn_sync_required`**；第三乘员 → **409 `max_two_riders`**；第二乘员上单座战马 → **409 `mount_full`**；以上均在创建 job 前拒绝且状态快照不变。

### 2.3 容量、换人/移除与组合隔离

- 真实 Mac probe（`mount_probe.json`）分别验证开发夹具：战马 1 座 `cross_saddle`、战象 2 座 `seated_elephant`、战车 2 座 `standing_chariot` + `wheel_L/wheel_R`；每类均经过真实 Blender + Godot 合成并产出 `artifacts/{horse,elephant,chariot}/` 的 `composed.glb`、`release_manifest.json`、`compose_report.json`、`inspect_report.json`、`godot_report.json`。
- `artifacts/chariot_swapped/` 记录真实删除 `seat_1` 并把 `seat_0` 换为第二名 rider 后的重新合成：`rider_count=1`、`seat_ids=[seat_0]`、原 `chariot` release 文件 SHA 不变、马/象两套无关组合 riders 原样不变、新 release 独立且前缀不覆盖旧 release。
- 第三人、错误动作、坏姿态、关闭转向、终态再组合均在 `/api/mounts/combinations`、`/api/mounts/profiles` 或 `/api/jobs` 创建任务之前完成拒绝；负例状态保护记录于 `mount_probe.json` 的 `negative` / `terminal_boundary`。

### 2.4 骑乘页真实 Chrome 证据

- `MountsView.vue` 新增 `data-mount-evidence` 验收证据区，读取真实组合报告并展示：座位/姿态与座位动作、位置/转向跟随误差、最大位移/最大转向、重复根位移/残留根通道、轮轴左右总转、滚动比与同步误差；原有终态边界提示和阻断错误保持可见。
- `round11_batch7_mounts_ui.py` 在真实 Chrome + 真实后台/Blender/Godot（临时 workspace）验证：3 个开发夹具容量、双座占满与第三乘员 API 409（`jobs_delta=0`）、姿态 `standing_chariot`、强制转向同步、根运动/轮轴证据、终态边界文案、刷新后组合与证据仍存在、480px 无横向溢出、浅色主题可用，**0 browser errors**。
- 实测证据文本：`standing_chariot · 2 座 · chariot_roll`；位置跟随误差 `0.0000m`、转向跟随误差 `1.73e-5°`、最大位移 `0.637m / 转向 45.00°`；`乘员重复根位移 否 · 残留根通道 0（已移除 6）`；`wheel_L 360.0° · wheel_R 360.0°`、`滚动比 1.000 · 同步误差 7.0e-4°`。
- 截图：`screenshots/was_round11_batch7_mounts_overview_1440x849.png`、`...seats_1440x849.png`、`...evidence_1440x849.png`、`...evidence_480x849.png`、`...evidence_light_1440x849.png`；`ui_smoke.log` → **`UI_SMOKE_OK`，18 屏 / cards=6 / 0 browser error**，另存 `screenshots/ui_smoke_05_mounts.png`。

## 3. 红 → 绿回归与完整验证

- 新增 `backend/tests/test_round11_batch7.py` **3 项**（总数 305 → 308，原有测试删除 0）：
  1. `test_terminal_composition_rejected_as_rider_mount_and_derivation`：真实组合终态副本作为 rider / mount / 普通派生输入全部 409，jobs/版本/文件无变化；修复前失败证据 `red_b7_01_terminal_recombination.log`（rider 返回 200）。
  2. `test_capacity_swap_remove_and_third_seat_no_side_effects`：单/双座、第三人/单座超员、关闭转向同步、真实双座合成、换人+移除后真实重合成、无关组合与旧 release 不变；修复前失败证据 `red_b7_02_turn_sync_required.log`（`turn_sync=false` 返回 200）。
  3. `test_real_root_motion_turn_sync_and_wheel_evidence`：临时 45° yaw + 根位移战车夹具真实 Blender/Godot 合成，验证轮轴、无重复根运动、位置与转向跟随证据；修复前失败证据 `red_b7_03_turn_root_rotation_follow.log`（缺少 `max_travel_rotation_deg`）。
- 修复后定向：`test_round11_batch7.py` **3/3 OK，17.839s**（`green_b7_targeted.log`）；轮轴/夹具旧测 `test_p5_mounts.py` **11/11 OK，55.103s**、`test_round5_mounts.py` **8/8 OK，17.381s**。
- 真实 Mac `round11_batch7_mount_probe.py` → **`ROUND11_BATCH7_REAL_PROBE_OK`**（`mount_probe.log` / `mount_probe.json`）：horse/elephant/chariot 正例、换人/移除、临时转向根运动、终态边界、错误动作/第三人/坏姿态/关闭转向负例全部通过；`read_only_unchanged=true`。
- 真实 Chrome `round11_batch7_mounts_ui.py` → **`ROUND11_BATCH7_MOUNTS_UI_OK`**（`chrome_mounts_ui.log`）；`ui_smoke.py` → **`UI_SMOKE_OK`**（`ui_smoke.log`）。
- 全量 `apps/warfire_asset_studio/scripts/run_tests.sh`（macOS arm64 + Blender 5.3.1 + Godot 4.8，默认 TMPDIR，PYTHONPATH 由脚本设置）→ **Ran 308 tests in 844.555s — OK，0 failure / 0 error / 0 skipped**（`full_tests.log`）；`vue-tsc --noEmit` 通过，Vite **108 modules / built in 1.18s**。
- 说明：首次全量尝试（`full_tests_first_attempt_failed.log`）暴露一个回归：`_upsert_profile` 对无版本资产的既有 API 测试因过早 `_version_info` 报 `missing_version`；已将终态检查限定为“有可用版本时执行”，保留无版本资产既有登记行为，仍由后续组合/合成强制要求真实版本并拦截终态。修复后 `test_round3_core...test_mount_profile_api_rejects_empty_wheel_config_for_vehicle` + `test_round11_batch7.py` **4/4 OK（17.722s）**，再跑全量 308 OK。

## 4. 原始只读 SHA 与证据清单

- `original_sha256.txt` 记录 horse/elephant/chariot 夹具、mannequin_rig/static、52 骨 Meshy、用户 `textured_mesh.glb` / `white_mesh.glb`、`test_asset_ledger.json` 的 SHA-256；probe 前后 `read_only_unchanged=true`，用户原件与底账未变。
- 主要证据文件：`repro_b7_01_*.log`、`mount_probe.{json,log}`、`artifacts/*`、`chrome_mounts_ui.log`、`ui_smoke.log`、`green_b7_*.log`、`red_b7_*.log`、`full_tests.log`、`full_tests_first_attempt_failed.log`、`original_sha256.txt`、`screenshots/*`、`git_diff_check.log`、`docs_links.log`。
- 卫生检查：`git diff --check` → `DIFF_CHECK_EXIT=0`；`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=144 links=825 images=1`；只读 SHA 复核 `sha256_verify.log` → `READ_ONLY_SHA_OK=True`。

## 5. 未验证项与边界

- **R11-B7-01/02/03 仍为“整改中 / 待监督独立复验”**，批次 7 不关闭、不进入批次 8；等待监督方基于新冻结快照独立复验。
- 本轮所有组合正例使用 `fixture=true / data_grade=development_fixture` 的项目开发夹具（含 temp 派生的转向/根运动夹具）；**不使用或冒充正式授权马/战象/战车美术样本**。真实独立马/象/车、独立建筑、剑/盾/剑鞘、宽衣农民等仍缺样阻塞；52 骨 Meshy 仍 `diagnostic_only`、来源/授权 missing，不计入验收覆盖。
- 未实机 Linux/Blender 4.3.2/Godot 4.7.2；未调用收费 API、上传资产、安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收、对外 Developer ID/公证。
- 12 个标准动作仍为 `basic_placeholder`；60Hz 插值握点漂移、脚滑等已有限制不因本批改变；不宣称正式骑乘/战车美术与最终动作验收完成。
