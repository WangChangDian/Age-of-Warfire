# 第十一轮收尾批次 11：交付包一致性与文档

> 状态：**R11-B11-01 / R11-B11-02 / R11-B11-03 整改中 / 待监督独立复验**。未 commit/push、未修改 `.supervision/`、未修改用户原始 GLB、未改写 `WarfireAssetStudio/` 只读交接包或 `/Users/wangchangdian/Downloads/WAS-final-audit` 历史审计包。
> 基线：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`，保留批次 0～10 全部未提交改动；正式环境 macOS Apple Silicon + Blender 5.3.1 + Godot 4.8。

## 1. 结论摘要

- **R11-B11-01（交接包差异裁决与清单）**：只读重算 `WarfireAssetStudio/SHA256SUMS` 91 项、`ui/SHA256SUMS` 27 项、`baseline/SHA256SUMS` 45 项，实际差异为 **主 4 / UI 3 / baseline 0**，共 7 条、涉及 4 个文件；逐项生成机器可读差异表并明确裁决：**全部保留旧包**，旧文件、旧 SHA256SUMS 与旧审计证据不覆盖。另建新版本交付快照 `delivery/round11-batch11-2027-01-02/`，以仓库根相对路径和统一 SHA-256 记录 2655 条（Release `.app` 2414 文件 + 前端 dist + 冻结源码/测试快照），旧审计包 12 文件只读清单化。
- **R11-B11-02（最终文档与事实同步）**：README、STATUS、PROJECT_LOG、PACKAGING、`.development/{FIX_LOG,PROGRESS,TEST_RESULTS}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md` 已同步为批次 11 整改中、批次 10 及更早正式关闭；更新 Release 事实为 **2414 文件 / 98 Mach-O / 514 SBOM packages / 91,456,554 bytes**；补齐 R10-19 真实 Blender 任务后无 `__pycache__`、2414 文件 digest 不变、strict codesign/`package_verify --smoke` 可复验说明；保持 ad-hoc、非 Developer ID、未公证、不对外分发边界；`ui54_results.csv` 仍为通过 15/部分 9/未执行 30（未执行不计通过）。
- **R11-B11-03（最终包/回归证据）**：最终 Release `WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`、strict codesign valid、`WAS_RELOCATED_SMOKE_OK`；`package_verify --smoke` 复跑真实 Blender 5.3.1 绑定后 `bundle_files=2414`、digest `88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5` 不变、`pycache=0`、strict codesign 仍通过；源码→Release→临时安装副本后端 **41/41** 且 target/dist/installed 三份 App 全量 2414 文件一致；完整 `run_tests.sh` → **Ran 321 tests in 889.876s — OK（0 failure / 0 error / 0 skipped）**，vue-tsc 通过、Vite **110 modules / built in 1.11s**。

## 2. 历史包 4+3 差异与裁决

完整逐项表：[`handoff_diff.csv`](handoff_diff.csv)；全部 101 个交接文件实际 SHA/bytes：[`handoff_snapshot.csv`](handoff_snapshot.csv)；旧审计包 12 文件：[`audit_snapshot.csv`](audit_snapshot.csv)；汇总：[`inventory_summary.json`](inventory_summary.json)。

| 清单 | 数量 | 差异 | 涉及文件与分类 | 裁决 |
|---|---:|---:|---|---|
| `WarfireAssetStudio/SHA256SUMS` | 91 | 4 | `START_CODEX.md`（交接包引用改为当前绝对路径）；`ui/README.md`、`ui/index.html`（项目名《终末纪元》→《烽火纪元》）；`ui/checks/acceptance.csv`（清单按 CRLF 口径，仓库 `.gitattributes` 检出 LF；CRLF 规范化哈希等于历史声明） | **保留旧包**；不覆盖旧文件/旧 SHA256SUMS；实际字节纳入新版本快照 |
| `WarfireAssetStudio/ui/SHA256SUMS` | 27 | 3 | `README.md`、`index.html`（项目名）；`checks/acceptance.csv`（CRLF/LF 检出表示） | **保留旧包**；不覆盖旧清单；新快照记录实际 SHA/bytes |
| `WarfireAssetStudio/baseline/SHA256SUMS` | 45 | 0 | 无差异 | **保留旧包**；与历史声明一致 |

关键裁决证据：`START_CODEX.md` 实际 SHA `7160826a…db8de27`（历史声明 `d19ec6dd…`）；`ui/README.md` 实际 `890e26a5…`；`ui/index.html` 实际 `76fee3cf…`；`acceptance.csv` 实际 LF `f7b2d3dd…`（历史 CRLF 声明 `e4997a65…`）；完整值见 CSV。旧审计包 `/Users/wangchangdian/Downloads/WAS-final-audit` 12 个文件全部实际重算并记录，未改动。

## 3. 新版本交付快照

- 目录：[`delivery/round11-batch11-2027-01-02/`](delivery/round11-batch11-2027-01-02/README.md)
- 机器清单：[`delivery_manifest.json`](delivery/round11-batch11-2027-01-02/delivery_manifest.json)、[`SHA256SUMS`](delivery/round11-batch11-2027-01-02/SHA256SUMS)（2655 条仓库根相对路径）、[`source_snapshot_sha256.txt`](delivery/round11-batch11-2027-01-02/source_snapshot_sha256.txt)。
- 版本：`round11-batch11-2027-01-02`；状态：整改中 / 待监督独立复验；来源：当前工作树真实构建产物，未伪造 clean Git 状态；排除 `.venv`、`node_modules`、构建缓存、`__pycache__`/`*.pyc`、私钥和 Token。
- Release：`apps/warfire_asset_studio/dist/Warfire Asset Studio.app`，**91,456,554 bytes**、**2414 files**、**98 Mach-O**、**514 SBOM packages**、0 symlink；`WAS_BUNDLE_VERIFY_OK`、`WAS_RELOCATED_SMOKE_OK`、strict codesign valid；**ad-hoc，非 Developer ID，未公证**。
- 一致性：`package_source_sync.py --self-test` 4/4；源码→dist→临时安装副本后端 **41/41**；target/dist/installed 三副本全量 App snapshot 均 **2414 files / 0 symlinks / digest `88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5`**。

## 4. R10-19 包安全复核

`package_verify.py 'apps/warfire_asset_studio/dist/Warfire Asset Studio.app' --smoke` 在隔离临时副本执行真实 Blender 5.3.1 绑定任务，输出：

```text
WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554
WAS_RELOCATED_BLENDER_BIND_OK files=2414 digest=88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5 pycache=0
WAS_RELOCATED_SMOKE_OK
```

脚本内部在 Blender 任务前后比较完整文件集/哈希摘要，任务后 `pycache=0`，重新执行 strict `codesign --verify --deep --strict` 与 bundle 树校验；外部另存 [`logs/codesign_verify.log`](logs/codesign_verify.log)。旧“任务后 `.app` 出现 `__pycache__`”仅保留为历史问题记录，当前包已由 R10-19 修复验证。

## 5. 真实命令与结果

```bash
# 只读清单/差异裁决
python3 apps/warfire_asset_studio/scripts/round11_batch11_inventory.py
# 新版本交付快照（真实冻结构建产物）
python3 apps/warfire_asset_studio/scripts/round11_batch11_delivery.py
shasum -a 256 -c docs/warfire_asset_studio/evidence/round11_batch11/delivery/round11-batch11-2027-01-02/SHA256SUMS
# 最终 Release 与包验证
WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender \
WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot \
apps/warfire_asset_studio/scripts/build_app.sh release
/usr/bin/python3 apps/warfire_asset_studio/scripts/package_verify.py \
  'apps/warfire_asset_studio/dist/Warfire Asset Studio.app' --smoke
# 源码→dist→安装副本
python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test
python3 apps/warfire_asset_studio/tests/package_source_sync.py \
  --bundle 'apps/warfire_asset_studio/dist/Warfire Asset Studio.app' \
  --installed '<临时安装目录>/Warfire Asset Studio.app' --json
# 完整回归
export WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot
apps/warfire_asset_studio/scripts/run_tests.sh
```

结果索引：

| 项目 | 实际结果 | 证据 |
|---|---|---|
| 只读清单 | `ROUND11_BATCH11_INVENTORY_OK`；主 91/4、UI 27/3、baseline 45/0、交接 101、审计 12 | `logs/inventory.log`、`inventory_summary.json` |
| 新版本快照 | `ROUND11_BATCH11_DELIVERY_OK`；2655 条 SHA-256；`shasum -c` 全部 OK | `logs/delivery_manifest_build.log`、`logs/delivery_sha_check.log` |
| Release | `WAS_BUNDLE_VERIFY_OK files=2414 macho=98 bytes=91456554`；strict codesign valid；`WAS_RELOCATED_SMOKE_OK` | `logs/build_app_release.log`、`logs/codesign_verify.log` |
| R10-19 | 真实 Blender 绑定后 `bundle_files=2414`、digest 不变、`pycache=0` | `logs/package_verify_smoke.log` |
| 三副本同步 | self-test 4/4；后端 41/41；全 App 2414 文件 digest 三者一致 | `logs/source_sync.json`、`logs/source_sync_selftest.log`、`logs/full_app_sync.json`、`logs/install_temp.log` |
| 批次 11 契约单测 | `test_round11_batch11.py` 3/3 — 只读清单/保留旧包、新快照 SHA、文档与 ui54 口径 | `logs/batch11_unit.log` |
| 完整 Mac 回归 | **Ran 321 tests in 889.876s — OK（0 failure / 0 error / 0 skipped）**；vue-tsc 通过；Vite **110 modules / built in 1.11s** | `logs/full_run_tests.log` |
| 只读原始文件 | 用户 GLB、夹具、测试底账 SHA 前后一致 | `original_sha256.txt`、`sha256_verify.log` |
| 文档与差异检查 | `DOC_LINKS_OK files=...`；`git diff --check` 退出 0 | `docs_links.log`、`git_diff_check.log` |

## 6. 修改文件与新增证据

- 清单/交付工具：`apps/warfire_asset_studio/scripts/round11_batch11_inventory.py`、`apps/warfire_asset_studio/scripts/round11_batch11_delivery.py`。
- 契约测试：`apps/warfire_asset_studio/backend/tests/test_round11_batch11.py`（3 项；既有 318 项保留，总 321）。
- 文档：`apps/warfire_asset_studio/README.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`、`docs/warfire_asset_studio/PACKAGING.md`、`docs/warfire_asset_studio/PROGRESS.md`、`docs/warfire_asset_studio/QA_RESULTS.md`、`.development/{FIX_LOG,PROGRESS,TEST_RESULTS}.md`。
- 证据：`docs/warfire_asset_studio/evidence/round11_batch11/**`（本 README、清单 CSV/JSON、日志、新版本交付快照）；旧 `docs/warfire_asset_studio/evidence/round11_batch10/` 保留只读参考。

## 7. 未验证与最终门边界

- 未修改历史 `WarfireAssetStudio/` 或下载审计包；旧清单仍保留历史声明，实际差异以新快照清单为准，不把历史差异伪改成“一直通过”。
- `delivery_ready=false`：真实底账仍为 9 路径 / 7 唯一 SHA / 2 重复组 / 0 eligible / 9 类缺样阻塞；52 骨 Meshy 仍 `diagnostic_only`，12 动作仍 `basic_placeholder`；`ui54_results.csv` 的 30 项未执行不计通过。
- ad-hoc 包不是 Developer ID/未公证，不对外分发；未做收费 API、上传资产、安装 TRELLIS.2、Linux/Blender 4.3.2/Godot 4.7.2、长时浸泡、正式复杂美术人工验收或最终正式发布门独立复验。
- 最终状态仍为“整改中 / 待监督独立复验”；等待监督方基于本批次冻结快照独立复验后再决定是否关闭，未 commit/push、未修改 `.supervision/`。
