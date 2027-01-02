# Round 11 Batch 3.2 Evidence

> 状态：**R11-B3-02 整改中 / 待监督独立复验，批次 3 不关闭**。本目录只记录开发方在隔离临时 workspace/临时 GLB 副本上的实际执行证据；不替代监督方独立复验。批次 3.1 的 R11-B3-01-R1/R11-B3-03-R1/R11-B3-03-R2 已由监督复验通过。

## 范围与基线

- Worktree：`/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`
- Branch / HEAD：`was-final-audit-batch0` / `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`
- 保留批次 0 / 0.1 / 1 / 2 / 2.1 / 3 / 3.1 全部未提交改动；未 `git commit` / `git push`，未修改 `.supervision/`，未修改用户原始 GLB。
- 正式环境：macOS Apple Silicon + Blender 5.3.1 + Godot 4.8。
- 本批范围：仅修复 R11-B3-02 真实绑定诊断证据链及 UI 接入；不开始自动绑骨精度、动作/装备联动、异构骨架、骑乘、渲染或打包。

## 根因与整改摘要

- **根因**：`AssetGovernanceRegistrationBody` 接受任意 `diagnostic: dict`，`register_asset()` 原样入库，`_binding_diagnostic_valid()` 只比较客户端填写的字符串；不启动 Blender、无 job、无报告即可令 `binding_required` 登记返回 `coverage_ready`。
- **去自证**：移除公共 body 的 `diagnostic`；`register_asset()` 不再接受或持久化客户端诊断；registration 评估不再复用历史 `diagnostic_json`。
- **服务端签发**：DB schema 13 新增 `asset_binding_diagnoses`（id/asset/version/content SHA/bytes/job_id/report_path/report_sha256/rule_version/blender_version/created_at/evidence）；新增受信 `binding_diagnosis` job 与真实 Blender 5.3.1 适配器 `binding_diagnose.py`，对 workspace 内临时副本真实导入、检查蒙皮/权重并旋转权重大骨测真实网格形变；未蒙皮人形先经既有 `bind_template.py` 在临时副本真实绑定再验证（非人形未蒙皮明确失败）；不改原件、不产生版本/发布指针。
- **API**：新增 `POST /api/assets/{id}/governance/diagnose`（创建/复用运行中 job，已有有效记录可复用，`force` 重跑）与 `GET /api/assets/{id}/governance/diagnoses`；`GET /governance` 返回当前 `binding_diagnosis` 状态。
- **校验**：`_binding_diagnostic_valid()` 校验 DB 记录、asset/version/content SHA/bytes、诊断时间、显式矩阵内 Blender 5.3.1、job 类型/state/asset/version/期望 SHA/bytes/result diagnosis_id/report_sha256、workspace 内报告文件及 SHA/工具/规则/内容/验证对象路径与 SHA/未绑定顶点=0/真实形变；fresh_bind 额外校验 bind_template 报告文件/SHA/输入不变/输出 SHA/rest record；任一不符保持 `sample_diagnostic_missing`（内容变化 `sample_sha_mismatch`）。
- **UI**：InspectView 对 `binding_required` 类别显示真实绑定诊断块、状态徽标、记录摘要/错误与运行/重新运行按钮，轮询 job；未取得服务端 `status=passed` 记录前禁用保存，失败/缺失明确 blocked；既有普通/标签/登记恢复流程保留。

## 实际结果摘要

| 验证 | 结果 | 证据文件 |
|---|---|---|
| 监督绑定来源探针（旧快照红） | 伪造 `diagnostic` 请求：HTTP 200 / `coverage_ready` / `coverage_eligible=true` | `red_binding_provenance_snapshot.log`、`.json` |
| 监督绑定来源探针（当前绿） | 同一伪造请求：HTTP 200 / `sample_diagnostic_missing` / `coverage_eligible=false` / 无 job/DB 记录 | `binding_provenance_probe.log`、`.json` |
| 新增 4 项回归红测（旧快照） | `Ran 4 tests in 1.562s — FAILED (failures=2, errors=2)` | `red_new_regressions_against_batch3_1_snapshot.log` |
| 新增 4 项回归绿测（当前） | `Ran 4 tests in 14.283s — OK` | `green_new_regressions.log` |
| 治理文件 23 项 | `Ran 23 tests in 21.770s — OK` | `targeted_23_tests.log` |
| 完整 Mac 回归（`run_tests.sh`，默认 TMPDIR） | `Ran 278 tests in 704.880s — OK`，0 failure / 0 error / 0 skipped；`vue-tsc` 通过、Vite `108 modules / 1.54s` | `full_tests.log` |
| 真实服务端绑定诊断探针 | `ROUND11_BATCH3_2_REAL_BINDING_DIAGNOSIS_OK`：已蒙皮验证与临时真实绑定两例均 `coverage_ready`、`binddiag_*`、报告 SHA 可核验、源 GLB SHA 不变、无版本/指针 | `real_binding_diagnosis_probe.log`、`.json`、`.py`、`real_binding_diagnosis_*_report.json` |
| 真实 Mac 普通资产探针 | `ROUND11_BATCH2_REAL_PROBE_OK`（Blender 5.3.1 + Godot 4.8，普通资产不误伤） | `real_mac_probe.log`、`.json` |
| 真实 Chrome 治理 UI（含绑定诊断） | `ROUND11_BATCH3_GOVERNANCE_UI_OK`：未诊断禁用保存；真实诊断通过后保存→`coverage_ready`；失败诊断错误可读/保存禁用/保持 blocked；既有标签/登记恢复保留；0 browser error | `governance_ui.log`、`was_round11_batch3_ui_binding_diagnosed.png`、`was_round11_batch3_ui_governance_recovered.png`、`was_round11_batch3_ui_governance_registered_ready.png` |
| 旧前置 UI 回归 | `ROUND11_BATCH2_PRECONDITION_UI_OK` | `batch2_ui_regression.log` |
| 全 UI 冒烟 | `UI_SMOKE_OK`（18 屏、`cards=6`、0 browser error） | `ui_smoke.log` |
| 监督其余探针复跑 | `version_action_probe`、`refresh_probe`、`logic_probe`、`delivery_purpose_probe`、`ui_gap_probe` 全部通过 | 同名 `.log`/`.json` 与对应 PNG |
| 静态底账 | 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类 blocked / 3 诊断项保留 / `delivery_ready=false`；资源 ledger SHA 前后均 `aec0ef60…` 未变 | `asset_ledger.json`、`coverage_matrix.json`、`raw_hashes.json`、`summary.json` |

真实绑定诊断探针关键结果：

- `skinned_mannequin`（`mannequin_rig.glb`）：diagnosis `binddiag_69bb8b01267f`，report SHA-256 `243cb65c252be5364c77c058d0da565ce2ad37c5d0ca48301d54111510c20e07`，`binding_mode=verify_existing_skin`，`coverage_ready`。
- `fresh_bind_mannequin`（`mannequin_static.glb`）：diagnosis `binddiag_6a4e9dd4d3f2`，report SHA-256 `eb519251c1743ce9e91e5ea0c7e942b4c60beca61b1c73f1d2f41056c2eb387e`，`binding_mode=fresh_bind`，`coverage_ready`。
- 两例源 GLB SHA-256 前后不变，均无新版本/发布指针。

## 复现命令

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0
export WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot
export PYTHONPATH=apps/warfire_asset_studio/backend

# 治理 23 项回归
apps/warfire_asset_studio/backend/.venv/bin/python -m unittest \
  apps.warfire_asset_studio.backend.tests.test_round11_batch3 -v

# 完整后端 + 前端构建
apps/warfire_asset_studio/scripts/run_tests.sh

# 真实服务端绑定诊断探针（临时 workspace）
apps/warfire_asset_studio/backend/.venv/bin/python \
  docs/warfire_asset_studio/evidence/round11_batch3_2/real_binding_diagnosis_probe.py

# 真实 Chrome 治理 UI（含真实绑定诊断成功/失败路径）
PYTHONPATH=apps/warfire_asset_studio/backend:apps/warfire_asset_studio/backend/tests \
WAS_R11_B3_SCREEN_DIR="$PWD/docs/warfire_asset_studio/evidence/round11_batch3_2" \
apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/round11_batch3_governance_ui.py

# 静态底账（不写回资源 ledger）
apps/warfire_asset_studio/backend/.venv/bin/python -m warfire_asset_studio.asset_governance \
  --repo-root "$PWD" \
  --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json \
  --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3_2
```

## 原始资产与底账只读校验

```text
31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8  WarfireAssetStudio/测试GLB模型/古埃及/士兵/textured_mesh.glb
22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291  WarfireAssetStudio/测试GLB模型/古埃及/士兵/white_mesh.glb
aec0ef60e0f83fb70c7eadc92105584f26080b4ef19db347a1a21952086ec82a  apps/warfire_asset_studio/resources/test_asset_ledger.json
```

上述三份文件在本轮运行前后 SHA-256 均未变化。

## 未验证与状态边界

- **R11-B3-02 仍为整改中 / 待监督独立复验，批次 3 不关闭**，等待监督方基于新冻结快照独立复验。
- 缺样类别（独立建筑、独立战象躯干/象鼻、无骑手战马、战车、剑、盾、剑鞘、宽衣农民）保持**缺样阻塞**；现有 9 份文件来源/授权仍 `missing`，`delivery_ready=false`。
- 未调用收费 API、未上传资产、未安装 TRELLIS.2、未联网下载样本；未实机 Blender 4.3.2；未做正式复杂美术人工验收、Tauri 桌面逐按钮人工验收或长时压力测试。
- 方案 A 仍显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）。
