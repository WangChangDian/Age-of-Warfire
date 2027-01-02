# WAS 第十一轮收尾批次 3 证据（真实测试资产治理）

状态：**整改中 / 待监督独立复验**。缺样类别保持**缺样阻塞**，不自行关闭任何监督问题。

## 机器可读底账

- `asset_ledger.json`：完整评估结果（记录、诊断、重复组、覆盖矩阵、summary）。
- `coverage_matrix.json`：验收/诊断覆盖矩阵。
- `raw_hashes.json`：实际重算 SHA-256、字节数、记录值、覆盖资格与阻断码。
- `summary.json`：底账摘要。

生成命令：

```bash
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  -m warfire_asset_studio.asset_governance \
  --repo-root "$PWD" \
  --ledger apps/warfire_asset_studio/resources/test_asset_ledger.json \
  --write-ledger \
  --report docs/warfire_asset_studio/evidence/round11_batch3/asset_ledger.json \
  --evidence-dir docs/warfire_asset_studio/evidence/round11_batch3
```

当前真实结果：**9 路径 / 7 唯一 SHA / 2 对重复（建筑×战象冲突） / 0 可计入覆盖 / 9 个验收 requirement 全部 blocked / 3 个诊断 requirement 保留**；现有 9 份文件来源与授权均为 `missing`。

## 缺样/授权阻断

以下类别尚无独立、来源授权齐全且可核验的样本：

- 独立建筑（现有两份与战象目录逐字节相同，类别冲突）
- 独立战象躯干（现有两份与建筑目录逐字节相同；未独立确认）
- 战象象鼻控制/验收（单列）
- 无骑手战马
- 独立战车
- 独立剑
- 独立盾
- 独立剑鞘
- 宽衣农民

现有诊断项保留：剑盾兵（贴图/白模）、士兵（贴图/白模）、Meshy 52 骨自带动作。上述均为结构诊断，不等同实机绑定/人工美术验收。

## 测试与真实运行证据

- `red_before.log`：实现前 `Ran 9 tests in 0.620s — FAILED (failures=3, errors=6)`。
- `green_after.log`：实现后 `Ran 9 tests in 5.355s — OK`。
- `full_tests.log`：完整 `run_tests.sh`，`Ran 264 tests in 657.278s — OK`（0 skipped），Vite 108 modules / 1.07s。
- `real_mac_probe.log` / `real_mac_probe.json`：真实 Blender 5.3.1 + Godot 4.8 普通资产临时 workspace 回归 `ROUND11_BATCH2_REAL_PROBE_OK`，证明未登记普通资产不被治理门禁误伤。
- `governance_ui.log`、`was_round11_batch3_ui_governance_blocked.png`、`was_round11_batch3_ui_governance_ordinary.png`：真实 Chrome `ROUND11_BATCH3_GOVERNANCE_UI_OK`。
- `batch2_ui_regression.log`：真实 Chrome `ROUND11_BATCH2_PRECONDITION_UI_OK`。

## 只读原件

- `textured_mesh.glb`: `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`
- `white_mesh.glb`: `22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291`

未调用收费 API、未安装 TRELLIS.2、未实机 Blender 4.3.2、未改 `.supervision/`、未改历史 `evidence/final-review/*`、未改用户原始 GLB。
