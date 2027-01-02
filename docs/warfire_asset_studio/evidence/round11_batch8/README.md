# 第十一轮收尾批次 8 证据：同版本双产物渲染导出闭环

- 状态：**R11-B8-01、R11-B8-02、R11-B8-03 均为“整改中 / 待监督独立复验”**，本批不自行关闭、不进入批次 9。批次 7（含 7.1）已由监督独立复验通过并全部关闭。
- 基线：worktree `/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`，分支 `was-final-audit-batch0`，HEAD `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；保留批次 0～7.1 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS Apple Silicon（arm64）、Blender 5.3.1、Godot 4.8.stable.official.6b1d9928d；完整回归使用默认 TMPDIR。

## 1. 根因与整改范围

- **R11-B8-01 同版本双产物**：原渲染链只产出精灵图集/遮罩和精灵 Godot 报告，没有把同一源版本的动态 GLB 复制并绑定进渲染包，也没有独立 GLB 的 Godot 4.8 导入验收；manifest 缺少同版本契约、源 GLB SHA/字节数、双规则版本和导出时间绑定，无法阻止旧产物/错误版本冒充同版本包。
- **R11-B8-02 事件/音效、遮罩、阵营色与失败恢复**：原遮罩质量门禁只检查 alpha 对齐/灰度，不检查每帧真实存在禁染区与可染区；Godot 阵营色只检查粗粒度变化像素，未逐色验证禁染区不变、未证明共享图集实例；事件/音效更新和缓存命中没有统一校验事件清单字节数及双 Godot 报告；篡改 manifest 的未参与运算字段（例如 `render_parameters.samples`）缺少服务端摘要锚点。
- **R11-B8-03 回归/UI/证据**：缺少覆盖 96+96 动态双产物、静态单帧分流、事件/音效不重绘、八色共享图集、遮罩回滚、失败重试复用、缓存/报告/清单篡改和真实 Chrome/Blender/Godot 证据的批次级闭环。

实现：

- `rendering.py`：新增 `was-dual-artifact-export-v1` 合约、逐帧 `mask_stats`（opaque/禁染/可染像素）、严格遮罩区域门禁、基础/遮罩同网格/pivot/frame_coords 门禁，以及 `validate_dual_export_bundle()` 统一核验源 GLB SHA/字节数、图集/遮罩、事件/音效、双 Godot 报告与规则版本。
- `godot_sprite_verify.py` / `sprite_acceptance.gd`：精灵规则升为 `godot-sprite-atlas-v2`；Godot 真实导入后检查 8 方向/帧数/fps/循环/事件/音效、共享基础/遮罩纹理实例，并逐色验证 8 种阵营色只改可染区、禁染区像素不变。
- `pipeline.py`：渲染规则升为 `render-sprites-dual-v1`；校验源版本登记 SHA 与实际 GLB 一致；动态 8 方向×12fps×1s=96 帧、静态 1 帧单方向；新增独立 `godot_glb_verify`（`godot-animation-coverage-v3`），原子绑定 `model.glb`、`atlases/*_atlas.png`、`atlases/*_mask_atlas.png`、`events.json`、音效、`godot_sprite_report.json`、`godot_glb_report.json` 与 manifest；失败清理新建文件并保留原版本/latest/pointer，重试复用已完成步骤；渲染缓存校验同一双产物合约与摘要锚点。
- `render_events.py` / `api.py`：时间轴/音效修改只更新 `events.json`、引用声音和 manifest/Godot 复验，不重绘 96 帧；新增 `GET /api/renders/{id}/dual-export` 与 `file?kind=manifest|glb|events|sound`；遮罩编辑/时间轴同步更新 manifest 摘要锚点，篡改图集/遮罩/GLB/报告/清单或缓存未授权改写均 fail-closed。
- `godot_verify.py`：GLB 验收报告写入 `godot_version` 与规则版本，供包校验闭环。
- `frontend/src/views/ExportView.vue`：新增同版本双产物状态面板、逐项下载并核对 SHA-256、直接显示失败原因与恢复入口；保留既有散件导出布局和文案。

## 2. 自动化回归与负例

- 新增 `backend/tests/test_round11_batch8.py` 2 项（动态 96 帧/事件音效不重绘/八色/双报告/篡改与静态单帧/失败重试/遮罩回滚/缓存篡改），最终代码复跑：**Ran 2 tests in 65.832s — OK**（`logs/b8_after_anchor.log`）。
- 首轮改造真实暴露的红测：`logs/p3_dynamic_debug.log` 显示旧缓存命中回归（`cache_hit=false`）；修正 manifest 不使用固定报告哈希列表、由双层校验与摘要锚点核验后，`logs/p3_full_after_anchor.log`：**Ran 6 tests in 89.174s — OK**；`logs/round5_render_after_anchor.log`：**Ran 17 tests in 13.930s — OK**。
- 负例均通过：篡改 `model.glb`/图集/遮罩/Godot 报告/`dual_export.complete`/`render_parameters.samples` 被拒绝；静止模型遮罩删除可染区回滚；注入 GLB Godot gate 失败后只重跑失败步骤且不产生版本/指针；缓存与清单未授权改写被 `manifest_anchor_mismatch` 拒绝并重渲染。

## 3. 真实 Mac 探针（Blender 5.3.1 + Godot 4.8）

命令：`PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch8_dual_export_probe.py --output docs/warfire_asset_studio/evidence/round11_batch8/probe.json`（使用临时 workspace 与输入副本）。

- 结果：**`ROUND11_BATCH8_REAL_PROBE_OK`**（`logs/probe.log`、`probe.json`）。
- 静态建筑：源版本 `v0001`，1 方向×1 帧，基础/遮罩图集 32×32，`godot-sprite-atlas-v2` + `godot-animation-coverage-v3` 均实跑通过。
- 动态角色：源版本 `v0003`，`idle` 8 方向×12 帧=96 帧，1.0s/12fps 循环，基础和遮罩图集均 768×512；`mask_stats` 96/96 帧含禁染与可染区（最小禁染 160 / 可染 143 像素）；Godot 精灵 96 cells、8 色逐像素语义通过；GLB Godot `accuracy/coverage_complete=true`，覆盖 `elbow_test`/`idle`。
- 证据目录 `artifacts/static`（14 文件）与 `artifacts/dynamic`（204 文件，含 192 个帧文件、manifest、双报告、事件/音效、GLB、图集/遮罩、Blender stdout/stderr），复制后可独立通过 `validate_dual_export_bundle` 34 项检查；`probe.json` 保存源/产物 SHA 与篡改后恢复结果（`before_ok=false`、`after_restore_ok=true`）。
- 只读输入核对：`sha256_verify.log` → **`READ_ONLY_SHA_OK=True`**；用户 `textured_mesh.glb` SHA `31ba6714…efe8`、`white_mesh.glb` SHA `22699fb8…1291` 及夹具/底账均未变。

## 4. 真实 Chrome / UI / 全量验证

- `tests/round11_batch8_export_ui.py`（1440×849、480×849、浅色、阵营色、真实下载、篡改失败/恢复、0 browser error）：**`ROUND11_BATCH8_EXPORT_UI_OK`**（`logs/chrome_export_ui.log`、`round11_batch8_export_ui.json`）；下载 6 个双产物文件并逐一核对 SHA，篡改 GLB 后显示直接原因且不下载旧文件，恢复后重新导出；截图见 `screenshots/was_round11_batch8_*`。
- `tests/ui_smoke.py`：**`UI_SMOKE_OK`**，18 屏、cards=6、0 browser error（`logs/ui_smoke.log`、`screenshots/ui_smoke_*`）。
- 前端 `npm run typecheck` 通过；Vite build **108 modules / 1.13s**；完整 `apps/warfire_asset_studio/scripts/run_tests.sh`（默认 TMPDIR）：**Ran 310 tests in 936.454s — OK，0 failure / 0 error / 0 skipped**（`logs/full_run_tests.log`）；既有 308 项测试未删除、未跳过，新增 2 项批次 8 回归。
- `git diff --check` / 文档链接检查结果见 `git_diff_check.log`、`docs_links.log`。

## 5. 未验证项与边界

- 本批所有正例仅使用开发夹具（静态建筑与动态 mannequin 行为夹具），不是正式授权复杂美术；未对用户原始 `textured_mesh.glb`/`white_mesh.glb` 做本批渲染或修改。
- 真实底账仍为 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`；独立建筑、战象、战象象鼻、无骑手战马、战车、剑、盾、剑鞘、宽衣农民仍缺样阻塞；52 骨 Meshy 仍 `diagnostic_only`，12 动作仍 `basic_placeholder`，60Hz 握点漂移/脚滑未设硬门禁。
- 未实机 Linux/Blender 4.3.2/Godot 4.7.2（不为旧环境加兼容代码）；未调用收费 API、未上传资产、未安装 TRELLIS.2；未做长时压测、正式复杂美术人工验收、Tauri 原生逐按钮验收、对外 Developer ID/公证。
- 旧独立浏览器脚本 `tests/round5_export_ui_regression.py` 不在 `run_tests.sh` 内；本轮试跑在其直接提交 `attack/draw_weapon` actions 时被既有的“攻击需要右手装备”前置门禁 409 阻断，未放宽该门禁；对应渲染/缓存/遮罩兼容由 `test_round5_render.py` 17/17 与 `test_p3_render.py` 6/6 覆盖。
