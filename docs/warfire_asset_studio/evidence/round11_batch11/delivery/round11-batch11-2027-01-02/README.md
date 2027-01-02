# WAS 交付快照：round11-batch11-2027-01-02

> 状态：**整改中 / 待监督独立复验**。本目录是新版本交付清单，不覆盖旧版
> `WarfireAssetStudio/` 交接包或 `/Users/wangchangdian/Downloads/WAS-final-audit`
> 历史审计包。最终是否可交付由监督方独立复验决定。

## 版本与来源

- 快照版本：`round11-batch11-2027-01-02`；生成日期：2027-01-02；来源为当前
  `was-final-audit-batch0` 工作树的真实构建产物。
- 源码 HEAD：`1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；工作树仍保留批次 0～10
  全部未提交改动，未 commit、未 push，不能用“clean HEAD”冒充冻结快照；以
  `source_snapshot_sha256.txt` 与 `delivery_manifest.json` 作为冻结标识。
- 默认 Release 产物：`apps/warfire_asset_studio/dist/Warfire Asset Studio.app`；
  便携/安装说明与历史事实见 `docs/warfire_asset_studio/PACKAGING.md`。

## 冻结产物事实

- Release：`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`；
  `WAS_RELOCATED_SMOKE_OK`；strict `codesign --verify --deep --strict` 通过。
- 签名性质：仅本机内部 ad-hoc（`--sign -`）签名；**不是 Developer ID，未公证，不对外分发**。
- 前端：`apps/warfire_asset_studio/frontend/dist`（Vite 110 modules）；源码、Release、
  target bundle 与临时安装副本的 app 快照 digest 均为
  `88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5`（2414 files/0 symlinks）。
- R10-19：临时 App 副本运行真实 Blender 绑定后 bundle 文件数/全量 digest 不变，
  `pycache=0`，strict codesign 与 `package_verify --smoke` 均通过；证据见
  `../../logs/package_verify_smoke.log`。

## 历史包裁决

- 旧 `WarfireAssetStudio/` 交接包保持只读；历史主清单 91 项有 4 处、UI 清单 27 项
  有 3 处声明与实际字节差异，baseline 清单 45 项无差异。
- 全部差异裁决为**保留旧包**：不覆盖旧文件/旧 SHA256SUMS、不改写审计历史；实际
  字节作为本新版本快照记录。逐项对照见 `../../handoff_diff.csv` 与
  `../../inventory_summary.json`。
- 旧 `/Users/wangchangdian/Downloads/WAS-final-audit` 审计包保持只读，逐文件清单见
  `../../audit_snapshot.csv`。

## 清单核对

从仓库根目录运行：

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0
python3 apps/warfire_asset_studio/scripts/round11_batch11_inventory.py
python3 apps/warfire_asset_studio/scripts/round11_batch11_delivery.py
shasum -a 256 -c docs/warfire_asset_studio/evidence/round11_batch11/delivery/round11-batch11-2027-01-02/SHA256SUMS
```

`SHA256SUMS` 的相对路径均以仓库根目录为基准，列出完整 Release `.app` 2414 个运行
文件、前端生产 dist 与冻结源码/测试快照；排除 `.venv`、`node_modules`、构建缓存、
`__pycache__`、`*.pyc`、私钥和 Token。

## 已知边界

- `delivery_ready=false`；真实底账仍为 9 路径 / 7 唯一 SHA / 2 重复组 / 0 eligible /
  9 类缺样阻塞；52 骨 Meshy 仍为 `diagnostic_only`，12 个内置动作仍为
  `basic_placeholder`。
- `ui54_results.csv`（批次 10 证据）如实记录通过 15 / 部分 9 / 未执行 30；未执行
  项不计为通过。原生目录选择器、OS 下载/拖放、关闭确认逐按钮、Developer ID、公证、
  长时浸泡、Linux/Blender 4.3.2/Godot 4.7.2 均未在本批验证。
- 最终交付门仍等待监督方基于新冻结快照独立复验；未获最终通过前不写“正式可对外发布”。
