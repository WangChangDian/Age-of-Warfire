# Round 11 Batch 3.1 Evidence

> 状态：**整改中 / 待监督独立复验**。本目录仅记录开发方在隔离临时 workspace 上的实际执行证据；不替代监督方独立复验，不声明任何 R11-B3 问题已关闭。

## 范围与基线

- Worktree：`/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`
- Branch / HEAD：`was-final-audit-batch0` / `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`
- 保留批次 0 / 0.1 / 1 / 2 / 2.1 / 3 全部未提交改动；未 `git commit` / `git push`，未修改 `.supervision/`，未修改用户原始 GLB。
- 正式环境：macOS Apple Silicon + Blender 5.3.1 + Godot 4.8。
- 本批范围：R11-B3-03-R1（版本/SHA 绑定，含 `diagnostic_only`）、R11-B3-01-R1（刷新重新授权）、R11-B3-02-R1（用途与诊断策略、`delivery_ready`）、R11-B3-03-R2（首屏真实恢复 UI）。

## 实际结果摘要

| 验证 | 结果 | 证据文件 |
|---|---|---|
| 批次 3.1 红测（实现前 17 项） | `Ran 17 tests in 5.650s — FAILED (failures=8)` | `red_before.log` |
| 批次 3.1 绿测（修复后 17 项） | `Ran 17 tests in 6.285s — OK` | `green_after.log` |
| 新增 `delivery_ready` 边界红→绿 | 旧逻辑脏诊断行仍 `delivery_ready=true`（FAIL）→ 修复后 PASS | `delivery_ready_diag_red.log`、`delivery_ready_diag_green.log` |
| 新增 `diagnostic_only` 版本绑定红→绿 | 旧逻辑 v0002 返回 `diagnostic_only`（FAIL）→ 修复后 `sample_version_mismatch` 且不阻断普通编辑（PASS） | `diagnostic_only_version_red.log`、`diagnostic_only_version_green.log` |
| 治理定向 19 项 | `Ran 19 tests in 6.977s — OK` | `targeted_19_tests.log` |
| 完整 Mac 回归（`run_tests.sh`，默认 TMPDIR） | `Ran 274 tests in 653.801s — OK`，0 failure / 0 error / 0 skipped；`vue-tsc` 通过、Vite `108 modules / 1.12s` | `full_tests.log` |
| 监督 `version_action_probe` | v0002 gate `ok=false/code=sample_version_mismatch`，batch execute 409，`jobs_after_execute=[]` | `version_action_probe.log`、`version_action_probe.json` |
| 监督 `refresh_probe` | `before_eligible=true` → 篡改后 `false` → refresh 后仍 `false`；category `unconfirmed`、source/authorization `missing`、SHA changed `true` | `refresh_probe.log`、`refresh_probe.json` |
| 监督 `logic_probe` | `diagnostic_only` `status=diagnostic_only/ok=true/coverage=false`；rigged farmer 强制 `binding_required`、`structural_only` → `sample_diagnostic_missing` | `logic_probe.log`、`logic_probe.json` |
| 监督 `delivery_purpose_probe` | 仅 `diagnostic_only` 登记时 `delivery_ready=false`、`eligible_records=0`、`acceptance_covered=0/9` | `delivery_purpose_probe.log`、`delivery_purpose_probe.json` |
| 监督 `ui_gap_probe`（1440×849 Chrome） | 治理卡 `top=178.125 / bottom=379.297 / visible=true`；tagged/registered 点击主按钮后 `editableControlsInCard=11`；`browser_errors=[]` | `ui_gap_probe.log`、`ui_gap_probe.json`、`ui_gap_tagged_blocked.png`、`ui_gap_registered_blocked.png` |
| 真实 Mac 普通资产探针 | `ROUND11_BATCH2_REAL_PROBE_OK`（Blender 5.3.1 + Godot 4.8，临时 workspace，普通未登记资产不误伤） | `real_mac_probe.log`、`real_mac_probe.json` |
| 真实 Chrome 治理 UI | `ROUND11_BATCH3_GOVERNANCE_UI_OK`（真实登记/编辑、保存、取消登记仍 blocked、移除 tag 恢复 ordinary） | `governance_ui.log`、`was_round11_batch3_ui_governance_recovered.png`、`was_round11_batch3_ui_governance_registered_ready.png` |
| 旧前置 UI 回归 | `ROUND11_BATCH2_PRECONDITION_UI_OK` | `batch2_ui_regression.log` |
| 全 UI 冒烟 | `UI_SMOKE_OK`（18 屏、`cards=6`、0 browser error） | `ui_smoke.log` |
| 真实静态底账 | 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类 blocked / 3 诊断项保留 / `delivery_ready=false`；9 份文件来源与授权均 `missing` | `asset_ledger.json`、`coverage_matrix.json`、`raw_hashes.json`、`summary.json` |

## 复现命令

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0
export PYTHONPATH=apps/warfire_asset_studio/backend

# 治理定向回归
apps/warfire_asset_studio/backend/.venv/bin/python -m unittest \
  apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v

# 完整后端 + 前端构建（Mac 默认 TMPDIR）
export WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot
apps/warfire_asset_studio/scripts/run_tests.sh

# 静态底账（不写回资源 ledger）
apps/warfire_asset_studio/backend/.venv/bin/python -m warfire_asset_studio.asset_governance \
  --repo-root "$PWD" \
  --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json \
  --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3_1
```

真实 Mac/Chrome 探针与监督探针复跑方式见 `.development/TEST_RESULTS.md`；所有真实测试使用临时 workspace 与临时 GLB 副本。

## 原始资产只读校验（未变化）

```text
31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8  WarfireAssetStudio/测试GLB模型/古埃及/士兵/textured_mesh.glb
22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291  WarfireAssetStudio/测试GLB模型/古埃及/士兵/white_mesh.glb
```

## 未解决与状态边界

- **R11-B3-01 / R11-B3-02 / R11-B3-03 仍为整改中 / 待监督独立复验**；开发方不自行关闭，等待监督方基于新冻结快照独立复验。
- 独立建筑、独立战象躯干、战象象鼻控制、无骑手战马、战车、剑、盾、剑鞘、宽衣农民均为**缺样阻塞**；本批未伪造样本，现有 9 份文件来源/授权仍为 `missing`，`delivery_ready=false`。
- 未调用收费 API、未上传资产、未安装 TRELLIS.2、未联网下载样本；未实机 Blender 4.3.2；未做正式复杂美术人工验收、Tauri 桌面逐按钮人工验收或长时压力测试。
- 方案 A 仍显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1），本批未改变该约束。
