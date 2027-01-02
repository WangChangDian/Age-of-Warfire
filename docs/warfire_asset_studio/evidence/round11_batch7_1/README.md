# 第十一轮收尾批次 7.1 证据：旧骑乘报告缺少转向测量字段时不得显示为实测 0°

- 状态：**R11-B7-01、R11-B7-02 已由监督独立复验通过并关闭；R11-B7-03 仍为“整改中 / 待监督独立复验”；批次 7 不关闭，暂不进入批次 8。** 本目录记录 R11-B7-03-R1 定向整改证据，不自行关闭监督问题。
- 基线：worktree `/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`，分支 `was-final-audit-batch0`，HEAD `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；保留批次 0～6.2 及批次 7 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon（arm64）、Blender 5.3.1、Godot 4.8；完整回归使用默认 TMPDIR。

## 1. 阻断与根因

监督复验发现：真实合成后将持久化 `compose_report.json` 还原成批次 7 前旧 schema（移除每个 seat 的 `max_travel_rotation_deg`、`hips_rotation_follow_error_deg`），API 已无这两个字段，但 MountsView 证据区仍显示“转向跟随误差 0.000° / 最大转向 0.00°”。旧报告从未测量旋转跟随，却被呈现成 Blender + Godot 实算的 0 误差，属于证据失真。

根因：`MountsView.vue` 的 `maxNumber()` 对缺失/非法值使用 `Number(...) || 0`，`root_motion_channels ?? 0`、`root_motion_channels_removed ?? 0`、`duplicate_root_motion` 的布尔兜底也会把缺失测量伪装成实测 0/否；模板始终按数字渲染，没有区分“实测为 0”与“字段缺失/旧报告未测量”。

## 2. 修复（仅前端证据逻辑，不改 Blender/Godot 组合实现与阈值）

- `frontend/src/views/MountsView.vue`：
  - 新增严格 `finiteNumber` / `nonNegativeNumber` / `nonNegativeInteger`，拒绝 `null`、空字符串、非数、负距离/负角度、非整数通道数；`numberText` 缺失时返回 `未测量`，不再返回数值 0。
  - 对每个 seat 的 `hips_follow_error_m`、`hips_rotation_follow_error_deg`、`max_travel_m`、`max_travel_rotation_deg` 做**全 seat 严格聚合**：任一 seat 缺失/非法即整体 `未测量`；只有全部 seat 为有限非负数才显示实测最大/误差。
  - `root_motion_channels`、`root_motion_channels_removed`、`duplicate_root_motion` 严格校验；任一缺失时分别显示 `未测量`，不显示 0/否。
  - 轮轴总转、滚动比、同步误差同样按 `未测量` 处理；无轮轴配置且无轮轴证据时仍正确显示“不适用（无轮轴）”。
  - 证据区新增 `data-evidence-state="unmeasured|complete"`、`data-evidence-unmeasured-warning="true"` 与明确提示：“旧报告未测量或字段不完整（原因列表）：请点击下方‘合成并验证’重新生成报告后再验收；缺失项不会按 0 计。”标题在含未测项时改为“验收证据（未测量项需重新合成）”，不再声称 Blender + Godot 实算。
  - 旧报告只读；修复不写回/伪造历史报告。已有“合成并验证”按钮就是恢复入口，重新合成的新报告字段齐全后自动恢复正常数值。

## 3. 红 → 绿真实 Chrome 回归（旧 schema + 新 schema + 恢复）

新增 `apps/warfire_asset_studio/tests/round11_batch7_1_legacy_report_ui.py`：在隔离临时 workspace 真实启动 backend + Vite + headless Chrome + Blender 5.3.1 + Godot 4.8，真实合成临时转向战车，然后仅对临时 workspace 的持久化报告 JSON 移除两个旋转字段模拟旧 schema，再读取真实 API/Chrome DOM，最后点击页面“合成并验证”执行真实重新合成：

| 阶段 | 证据 | 结果 |
|---|---|---|
| 修复前旧报告 | `red_b7_03_legacy_report_ui.log` / `before_fix_legacy_report_ui.json` / `screenshots/before_fix_legacy_report_evidence_1440x849.png` | API 字段为空；UI 仍显示 `转向跟随误差 0.000°`、`转向 0.00°`；`ui_displays_measured_zero_for_missing_fields=true`、`ui_labels_legacy_missing_as_unmeasured=false` |
| 修复后旧报告 | `green_b7_03_legacy_report_ui.log` / `after_fix_legacy_report_ui.json` / `screenshots/after_fix_legacy_report_evidence_1440x849.png` | 旧报告两旋转字段显示 `未测量`；警告含 `旧报告未测量或字段不完整（转向跟随、旋转行程）` 与重新合成入口；`ui_displays_measured_zero_for_missing_fields=false`、`ui_labels_legacy_missing_as_unmeasured=true`；位置/根运动/轮轴等已测字段仍显示实测值 |
| 修复后其它缺失字段审计 | `after_fix_legacy_report_ui.json` / `screenshots/after_fix_incomplete_report_evidence_1440x849.png` | 再移除 `hips_follow_error_m`、`max_travel_m`、`root_motion_channels`、`root_motion_channels_removed`、`duplicate_root_motion` 后，全部显示 `未测量`；`ui_marks_missing_other_fields_unmeasured=true`，不出现伪 0/否 |
| 新报告正例 | `after_fix_new_report_evidence_1440x849.png` | 真实新合成报告显示 `转向跟随误差 1.73e-5°`、`最大转向 45.00°`、`位置跟随误差 0.0000m`、`残留根通道 0（已移除 6）`、`wheel_L 360.0° / wheel_R 360.0°`、`滚动比 1.000 / 同步误差 7.0e-4°` |
| 重新合成恢复 | `after_fix_resynthesized_report_evidence_1440x849.png` / `after_fix_legacy_report_ui.json` | 点击“合成并验证”后新 release 的 rotation 字段恢复为 `hips_rotation_follow_error_deg` + `max_travel_rotation_deg`；UI 恢复实测数值；`compose_recovery_clicked=true`、`resynthesized_report_restored=true` |

真实 Chrome 结果：**`ROUND11_BATCH7_1_LEGACY_UI_OK`，browser_errors=[]，fixture_sha_unchanged=true**。

## 4. 回归与验证

- 前端 `vue-tsc --noEmit` 通过；Vite build **108 modules / built in 1.15s**（`green_b7_1_frontend_build.log`）。
- 现有真实 Chrome 骑乘页脚本 `round11_batch7_mounts_ui.py` 通过：**`ROUND11_BATCH7_MOUNTS_UI_OK`**，新报告数值、480px、浅色、刷新持久化、换人/移除与第三乘员 409（jobs_delta=0）保持；日志 `green_b7_1_mounts_ui.log`，截图 `screenshots/was_round11_batch7_mounts_*.png`。
- `ui_smoke.py` → **`UI_SMOKE_OK`**，18 屏 / cards=6 / 0 browser error（`green_b7_1_ui_smoke.log`、`screenshots/ui_smoke_05_mounts.png`）。
- 真实 Mac `round11_batch7_mount_probe.py` 重跑 → **`ROUND11_BATCH7_REAL_PROBE_OK`**（`mount_probe.json` / `mount_probe.log`）：horse 1 座、elephant 2 座、chariot 2 座+双轮；seat 0.6374359m / 44.99998° / 转向跟随误差 1.73e-05°；wheel_L/R 约 359.999°；终态再组合 409 `terminal_multi_armature`；`read_only_unchanged=true`。
- 完整 `apps/warfire_asset_studio/scripts/run_tests.sh`（macOS arm64 + Blender 5.3.1 + Godot 4.8，默认 TMPDIR）→ **Ran 308 tests in 965.357s — OK，0 failure / 0 error / 0 skipped**（`full_tests.log`）；`vue-tsc` 通过，Vite **108 modules / built in 1.60s**。
- 夹具、用户 `textured_mesh.glb` / `white_mesh.glb`、`test_asset_ledger.json` 与测试底账 SHA 未变；`sha256_verify.log` → `READ_ONLY_SHA_OK=True`；`git diff --check` → `DIFF_CHECK_EXIT=0`、`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=145 links=825 images=1`（`git_diff_check.log` / `docs_links.log`）。

## 5. 边界与未验证项

- **R11-B7-01、R11-B7-02 已关闭不重开**；**R11-B7-03 仅保持“整改中 / 待监督独立复验”**，批次 7 不关闭，不自行进入批次 8。
- 所有组合仍仅使用 `fixture=true / data_grade=development_fixture` 行为夹具（仅 temp 派生转向/根运动夹具），不是正式授权马/象/车美术样本；真实底账 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false` 保持。
- 52 骨 Meshy 仍 `diagnostic_only`、12 动作仍 `basic_placeholder`；60Hz 握点漂移、脚滑等既有限制不改变；未实机 Linux/Blender 4.3.2/Godot 4.7.2；未调用收费 API、未上传资产、未安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收、对外 Developer ID/公证。
