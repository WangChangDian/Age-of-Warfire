# WAS 第八轮历史资产只读复查清单

- 生成时间：2026-12-27T01:10:52Z（本机内部工作区）
- 工具：`apps/warfire_asset_studio/backend/warfire_asset_studio/history_inventory.py`（SQLite `mode=ro&immutable=1` + `PRAGMA query_only=ON`，只读 manifest/GLB）
- 被审计工作区：`/Users/wangchangdian/Library/Application Support/Warfire Asset Studio/workspace`
- 完整 JSON 输出：`/tmp/was_r8_history_inventory.json`
- 审计前后 `was.sqlite3` SHA-256 均为 `312028383965744ab334d8cfedd5cc246ea08f04f4ebbb773e16dc3e397e6470`，工作区未产生 `-wal/-shm` 等新文件；`read_only=true`、`writes_performed=false`。

## 汇总

| 项目 | 数量/结果 |
|---|---|
| 资产 | 1（`asset_14684777de55` / `textured_mesh`，humanoid） |
| 版本 | 3（v0001 import；v0002 rig；v0003 equip） |
| 派生版本 | 2 |
| 需按当前规则人工复检 | 2 |
| 当前规则已验证 | 0 |

## 版本清单

| 版本 | 操作 | 状态 | 声明动作 | 已检查动作 | 缺检查动作 | 结论/原因 |
|---|---|---|---|---|---|---|
| `v0001` | import | imported | — | — | — | 原始导入，跳过派生复查 |
| `v0002` | rig | published | `elbow_test` | `elbow_test` | 无 | **需复检**：`legacy_or_missing_animation_rule_version`、`animation_coverage_incomplete` |
| `v0003` | equip | published | `elbow_test` | 无 | `elbow_test` | **需复检**：`legacy_or_missing_animation_rule_version`、`animation_coverage_incomplete` |

- v0002 artifact SHA-256（登记=实际）：`32dee704f6a516883a233704efa2704fd95bea3b81c94de6b18d8f358a0efdbc`
- v0003 artifact SHA-256（登记=实际）：`d40d33d23462a43990fd910e6479398842774d3ab07cf786f21c441c05167227`
- 上述历史版本**未被删除、覆盖、重新发布或自动修复**；本清单仅用于内部人工复查/重检排期。
