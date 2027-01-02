# 第十一轮收尾批次 5.1 证据：派生时间轴事件缓存一致性与 Godot 动画验证规则版本 v3

- 状态：**R11-B5-03 已由监督独立复验通过并关闭；R11-B5-01、R11-B5-02 仍为“整改中 / 待监督独立复验”；批次 5 不关闭，暂不进入批次 6。** 本目录只记录开发侧自测，不自行关闭监督问题。
- 基线：worktree `/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`、分支 `was-final-audit-batch0`、`HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；保留批次 0～5 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB、未改历史 `final-review/*`。
- 环境：macOS Apple Silicon、Blender 5.3.1、Godot 4.8、Python 3.13、真实 headless Chrome。
- 保留边界：真实测试资产治理批次 3、批次 4（R11-B4-01/02/03）已由监督正式关闭；R11-B5-03 已由监督关闭。真实底账仍为 9 路径 / 7 唯一 SHA / 2 对重复 / 0 eligible / 9 验收类缺样阻塞 / `delivery_ready=false`。

## 1. 根因与修改

| 事项 | 根因 | 本轮修改 |
|---|---|---|
| **R11-B5-01-R1 派生版本时间轴事件缓存不一致（阻断）** | `_execute_equipment_pipeline()` / `_execute_action_pipeline()` 的 `make_cache_key` 只含 items/actions/sockets/manual_ids 等参数，`equip`/`actions` 分支会丢弃额外字段；被保留片段的源手写 timeline 事件（内容+修订）未进入缓存身份。`_preserve_timeline_events()` 只在非缓存 publish 之后作为副作用执行，cache-hit 在更早处直接 return，完全没有补拷；若 publish 与事件复制之间中断，重试命中缓存后永远缺失事件。且原复制无条件 `replace_timeline_events(expected_revision=0)`，重试会抛 `TimelineRevisionConflict` 或覆盖目标状态。 | `db.py` 新增只读 `list_timeline_revisions()`；`pipeline.py` 新增 `_canonical_timeline_event()` / `_timeline_event_snapshot()`（逐动作规范化 `time_seconds/event_type/label/sound_id/target/metadata` + 排序 + 该动作 `revision`）、`_source_action_names()`、`_predicted_preserved_action_ids()`（镜像 `apply_actions.py: should_keep`）；`make_cache_key` 的 `equip`/`actions` 分支纳入 `timeline_events`。equip 以源版本**全部**已存事件为快照；actions 只以最终 **preserved_ids** 对应动作为快照（生成/替换的片段不参与、不复用旧事件）。`_preserve_timeline_events()` 改为幂等：仅当目标动作 `revision==0` 且无存储行时才复制，`TimelineRevisionConflict` 视为并发写入直接保留目标状态；非 preview 的 **cache-hit 路径也会调用**（补齐中断的 publish），actions cache-hit 同时按缓存 manifest 的 `action_details` 幂等补写 `db.record_asset_actions`。 |
| **R11-B5-02-R1 Godot 强制检查未升级规则版本（阻断证据口径）** | 批次 5 给 action 流程新增了强制 `clip_metadata` / 轨道骨名 / loop / 事件时间 / `import_fps` / `equipment_grip_checks` / socket 切换连续性检查，但 `GODOT_ANIMATION_VERIFY_RULE_VERSION` 与 GDScript `RULE_VERSION` 仍是 `godot-animation-coverage-v2`；`history_inventory._check_derived_version()` 只比较规则版本，旧式 v2 manifest（只有 `deformation_checks`）被报告为 `recheck_required=false / reasons=[]`。 | `godot_verify.py` Python 常量与 GDScript `const RULE_VERSION` 同步升为 **`godot-animation-coverage-v3`**（`_godot_step` 强制 `godot_result.rule_version == GODOT_ANIMATION_VERIFY_RULE_VERSION`、`_manifest_matches_version` 对缓存复用同样比对 `godot.rule_version` 与 `result.rule_version`，旧 v2 版本不会被当作当前缓存复用）。`history_inventory.py` 新增 `_animation_evidence_gaps()`：对 `actions/action` 要求 manifest `action_details`（覆盖全部片段）、`action_event_validation`(list)、result `clip_metadata`（覆盖全部片段）、`import_fps` 为正整数，有装备时还要求 `equipment_grip_checks` 覆盖全部片段；对 `equip` 要求 manifest `action_events`(list) 与本轮新增的 `action_details`(list)。缺失以 `animation_v3_evidence_missing:<key>` 计入 `recheck_required`；历史 manifest 只读，不重写、不改标。 |

### 修改文件清单（批次 5.1 新增/修改；此前批次未提交改动全部保留）

- 后端源码：`backend/warfire_asset_studio/pipeline.py`、`backend/warfire_asset_studio/godot_verify.py`、`backend/warfire_asset_studio/history_inventory.py`、`backend/warfire_asset_studio/db.py`。
- 后端测试：`backend/tests/test_round11_batch5.py`（+2 项：equip / actions 时间轴缓存失效与恢复）、`backend/tests/test_round8_history_inventory.py`（+1 项：v3 规则与新增证据要求）、`backend/tests/test_round8_actions_preserve.py`（规则版本断言 v2→v3）、`backend/tests/test_round11_batch5.py`（既有断言 v2→v3）。原有 295 项全部保留未删除。
- 真实浏览器探针测试辅助：`apps/warfire_asset_studio/tests/round11_batch5_animation_ui.py`（仅在选择模板前等待服务端前置条件加载完成，修复测试与网络响应的竞态；不删除、不降低任何断言）。
- 证据与文档：本目录（`probes/` 为监督探针副本，`red/`、`green/` 为复跑结果）、`apps/warfire_asset_studio/README.md`、`.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`、`docs/{STATUS,PROJECT_LOG}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md`。
- 未修改前端（无需 vue-tsc/build 之外的前端回归，`run_tests.sh` 仍会执行 typecheck 与 Vite build）；未修改 `.supervision/`、用户原始 GLB、历史 `final-review/*`；未 commit/push。

## 2. 行为与契约

### 时间轴事件缓存身份（R11-B5-01-R1）

- 快照字段：逐动作 `{action, revision, events:[{time_seconds, event_type, label, sound_id, target, metadata}]}`，事件按规范化 JSON 排序；`revision` 来自 `timeline_revisions`，即使事件被清空（revision 递增、无存储行）也会进入快照，因此**新增 / 修改 / 删除 / 删除后重建**都会改变缓存键。
- `equip`：装配保留源版本全部片段，快照覆盖源版本全部已存 timeline 事件。
- `actions`：只覆盖最终会被保留的 `preserved_ids`（按 `apply_actions.py` 的 `should_keep` 预测：`only_missing/keep` 且已存在，或 `replace` 下受保护的手工片段）。新建或替换的片段（例如源版本上同名 `idle` 的残留事件）**既不复制到派生版本、也不参与缓存身份**，修改它不会使缓存失效。
- 源事件未变化时，相同请求仍 `cache_hit=true` 复用原版本，不产生重复版本或重复事件。
- 幂等与恢复：`_preserve_timeline_events()` 只在目标动作 `revision==0` 且无存储行时复制；目标已有复制结果（上次成功或部分成功后重试）或用户对目标版本的独立编辑都**不会被覆盖、不会重复、不会抛 `TimelineRevisionConflict`**。非 preview 的 cache-hit 路径会补拷缺失事件，因此 publish 后、事件复制前中断的重试可自愈。actions 的 cache-hit 还会按缓存 manifest 的 `action_details` 幂等补写 `asset_actions` 记录（与首次发布等价）。
- 旧版本不可变：源事件从 E1 改为 E2 后新发布 v0004（actions）/ v0003（equip）携带 E2，旧派生版本仍保留其原有事件。

### preview 候选边界（固定，不开放确认）

- actions `preview=true` 产生的候选版本不复制手写 timeline 事件（`source=manifest_default, revision=0, events=[]`），也不切换 latest / published pointer。
- `POST /api/assets/{id}/versions/{candidate}/confirm` 对 actions 候选返回 **409**，候选保持 `state=candidate`，不会静默变成正式发布版本。
- 唯一正式发布路径是用**非 preview** 的正式任务重跑：若命中同一候选缓存键，会将其转为 published，并在该 cache-hit 路径补拷保留片段的源手写事件；回归已断言转换后的 published 版本 `source=stored` 且事件为当前源事件。若未来开放候选确认接口，必须先实现同等事件复制。

### Godot 动画验证规则 v3（R11-B5-02-R1）

- `GODOT_ANIMATION_VERIFY_RULE_VERSION = godot-animation-coverage-v3`，`VERIFY_GD` 内 `const RULE_VERSION := "godot-animation-coverage-v3"`；新的 `godot.rule_version` 与 `godot.result.rule_version` 均为 v3。v3 契约 = v2 全片段形变覆盖 + 批次 5 强制的 `clip_metadata`（轨道骨名/关键帧/时长/loop 应用结果/事件时长/import_fps）与 `equipment_grip_checks`（帧对齐握点漂移、切换前漂移、60Hz 步长、脱手、切换连续性）。
- `history_inventory._check_derived_version()` 只读：旧 v2 manifest → `legacy_or_missing_animation_rule_version` 且 `recheck_required=true`；把旧 manifest 直接改标 v3 也仍会因缺少 `action_details/action_event_validation/clip_metadata/import_fps`（有装备时 `equipment_grip_checks`；equip 为 `action_events`）被标 `animation_v3_evidence_missing:*` → `recheck_required=true`；完整 v3 证据的 actions / equipped actions / equip manifest 才 `recheck_required=false`。
- 不重写历史 GLB 与历史 manifest：需要迁移的历史版本按只读清单显式复验/重跑生成新版本。`TOOLCHAIN_SIGNATURE` 保持 `was-p2-blender53-godot48-r8`（本轮未改工具链/Blender/Godot 版本），旧 v2 缓存经 `_manifest_matches_version` 的规则版本比对被拒绝复用。

## 3. 失败前（red）→ 通过（green）

### 监督原探针等价复跑（副本置于本目录 `probes/`，输出写入本目录，不触碰 `.supervision/`）

| 探针 | 修复前（`red/`） | 修复后（`green/`） |
|---|---|---|
| `timeline_cache_probe.py`（actions） | `first_actions={version:v0003, cache_hit:false}`；源 v0002 的 `elbow_test` 由 E1 改 E2 后相同 actions 请求 → `{state:passed, version:v0003, cache_hit:true}`，v0003 仍为 E1，latest v0003 | 相同请求 → `{state:passed, version:v0004, cache_hit:false}`，v0004 事件 `E2-source-edited / target {v:2}`，`source=stored`，revision 1；latest v0004，版本序 v0001/v0002/v0003/v0004 |
| `equip_timeline_cache_probe.py` | 源 v0001 由 E1 改 E2 后相同 equip 请求 → `{version:v0002, cache_hit:true}`，v0002 仍为 `E1-equip-source` | 相同请求 → `{version:v0003, cache_hit:false}`，v0003 事件 `E2-equip-source-edited / target {v:2}` |
| `history_inventory_legacy_probe.py` | `current_rule_version=v2`；旧式 v2 manifest → `recheck_required=false, reasons=[]` | `current_rule_version=godot-animation-coverage-v3`；旧式 v2 manifest → `godot_rule_version=v2, recheck_required=true, reasons=[legacy_or_missing_animation_rule_version, animation_v3_evidence_missing:action_details, :action_event_validation, :clip_metadata, :import_fps]` |
| `preview_candidate_timeline_probe.py` | candidate `manifest_default / revision 0 / events []`；confirm 409；state 保持 candidate，latest v0002 | 相同（行为固定不变，已由新回归断言）；正式非 preview 重跑路径另行断言会补拷事件 |

日志：`red_timeline_cache_probe.log`、`red_equip_timeline_cache_probe.log`、`red_history_inventory_legacy_probe.log`、`red_preview_candidate_timeline_probe.log`；`green_*.log`；JSON 见 `red/*.json` 与 `green/*.json`。

### 新增自动回归（先红后绿）

- **修复前**：`PYTHONPATH=$PWD/backend .venv/bin/python -m unittest tests.test_round11_batch5.Round11Batch5ActionLibraryTests.test_equip_timeline_event_cache_invalidation_and_recovery tests.test_round11_batch5.Round11Batch5ActionLibraryTests.test_actions_timeline_event_cache_invalidation_and_recovery -v`（cwd `apps/warfire_asset_studio/backend`）→ **Ran 2 tests in 19.771s — FAILED (failures=2)**，两处均为 `AssertionError: 'manifest_default' != 'stored'`（publish 后 wiped timeline 的 cache-hit 重试没有补齐事件）。日志：`red_new_tests.log`。
- **修复前**：`python -m unittest tests.test_round8_history_inventory -v` → 新测试 `test_animation_rule_v3_and_new_evidence_are_required_for_actions_and_equip` FAIL：旧 v2 manifest 得到 `recheck_required=False`、`reasons=[]`、`godot_rule_version=godot-animation-coverage-v2`（终端摘要，原始日志未落盘）；原只读 inventory 测试 ok。
- **修复后**：同上两条 batch5 新回归 → **Ran 2 tests in 63.742s — OK**。日志：`green_new_tests.log`。
- **修复后定向**：`test_round11_batch5.py`（4 项）+ `test_round8_history_inventory.py`（2 项）→ **Ran 6 tests in 85.346s — OK**。日志：`targeted_batch5_51.log`。
- **受影响旧回归**：`test_round8_actions_preserve.py` + `test_round8_animation_gate.py` → **Ran 15 tests in 162.366s — OK**（日志 `targeted_r8.log`）；`test_round2_core.py` + `test_round3_core.py` → **Ran 22 tests in 18.236s — OK**（日志 `targeted_r2_r3.log`）。

新增回归覆盖：actions/equip 两条路径 E1→E2 修改后不再命中旧缓存并生成携带 E2 的新版本；删除事件、删除后重建事件均失效且正确复制；源未变仍 `cache_hit=true` 且不重复版本/事件；publish 后事件复制中断（直接清空目标版本 timeline 行模拟）经 cache-hit 重试补齐且幂等不重复；目标版本独立编辑不被 cache-hit 覆盖；生成/替换片段（同名 `idle`）的源残留事件不被复制也不使缓存失效；actions preview 候选不复制事件且 confirm 409，正式重跑转 published 时补拷事件。规则侧覆盖旧 v2、伪改标 v3、完整 v3 actions/equipped-actions/equip、缺 `equipment_grip_checks`、缺 `action_events` 等正反例。

## 4. 完整回归与真实环境

- `WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 默认 TMPDIR）：**Ran 298 tests in 807.880s — OK**，0 failure / 0 error / 0 skipped（既有 295 项全部保留 + 3 项 R11-B5.1 新回归：`test_round11_batch5.py` +2、`test_round8_history_inventory.py` +1）；`vue-tsc --noEmit` 通过；Vite **108 modules transformed，built in 1.09s**（仅既有 `GlbViewer` >500 kB chunk 提示）。日志：`full_tests.log`。

- **真实 Mac 批次 5 探针**：`apps/warfire_asset_studio/tests/round11_batch5_real_probe.py --output docs/warfire_asset_studio/evidence/round11_batch5_1/real_probe.json` → **`ROUND11_BATCH5_REAL_PROBE_OK`**：baseline 12 个标准人形动作全部真实 Blender 5.3.1 + Godot 4.8 验证（新 manifest/result `godot.rule_version=godot-animation-coverage-v3`）；0.72 均匀缩放副本仅尺度验证 6 动作；帧对齐握点漂移最大 1.81e-6 m、draw_weapon 13/13 帧烘焙误差 1.79e-7、结束后 hand.R 脱离 1.7467 m、`switch_continuity_ok=true`；60Hz 插值漂移（ranged_attack≈0.308 m、build≈0.169 m、attack≈0.075 m 等）继续如实作为占位质量局限；two_handed 409。日志/JSON：`real_probe.log`、`real_probe.json`。
- **真实 Mac 普通资产回归**：`round11_batch2_recovery_probe.py --output .../real_recovery_probe.json` → **`ROUND11_BATCH2_REAL_PROBE_OK`**（六行/换剑/补盾重试/取消/中断重启/损坏缓存/换版）。`real_recovery_probe.log`、`real_recovery_probe.json`。
- **真实 Chrome 新 UI**：`WAS_R11_B5_SCREEN_DIR=.../round11_batch5_1/screenshots apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch5_animation_ui.py` → **`ROUND11_BATCH5_ANIMATION_UI_OK`**：多选 5 动作（idle/walk/attack/block/draw_weapon）→单独试播 elbow_test 且选中保持 5→应用 v0004→重开 7 片段（attack/block/draw_weapon/elbow_test/idle/manual_wave/walk）；`action_events`/`action_event_validation`/`socket_bake`（13/13 帧，误差 1.79e-7）/`equipment_grip_checks` 断言通过；原地预览关闭 1.000000 m → 开启 0.000000 m、非根旋转 60.1852° 保留；0 browser error。日志 `chrome_animation_ui.log`；6 张截图 `screenshots/was_round11_batch5_*.png`。
- **既有 Chrome 回归**：`ui_smoke.py` → **`UI_SMOKE_OK`**（18 屏、cards=6、0 browser error）；`round11_batch4_calibration_ui.py` → **`ROUND11_BATCH4_CALIBRATION_UI_OK`**（v2 pre-bind manifest、1440×849/480×849/浅色、0 error）。日志：`chrome_ui_smoke.log`、`chrome_calibration_ui.log`。
- **测试辅助修复（不改产品逻辑）**：`round11_batch5_animation_ui.py` 原先在动作库模板行刚出现时立即点击复选框，与服务端 `preconditions` 响应存在竞态（未到时复选框按设计禁用并显示“正在读取服务端前置条件，请稍候”）。本轮仅在该点击前增加等待 `[data-template-id="idle"] input` 不再被禁用（20s 超时），未删除或降低任何断言；修复后该真实 Chrome 流程稳定输出 `ROUND11_BATCH5_ANIMATION_UI_OK`。
- **原始只读 SHA**（`original_sha256.txt`）：`textured_mesh.glb 31ba6714…efe8`、`white_mesh.glb 22699fb8…1291`、`mannequin_static.glb 907763b8…e25a`、`mannequin_rig.glb 465e5fb0…373e`、`test_asset_ledger.json aec0ef60…c82a`，与批次 5 记录一致（未变化）。
- **代码与文档卫生**：`git diff --check` 与 `python3 tools/check_docs_links.py` → 见 `git_diff_check.log`、`docs_links.log`。

## 5. 兼容性说明

- **旧正例**：`rig_control`、`static_control`、`blender_rig.glb`、`mannequin_rig.glb`、`mannequin_static.glb` 与用户 `textured_mesh.glb` / `white_mesh.glb` 的既有完整回归保持通过（含在完整 298 项内）；旧 18 骨模板、手工骨骼编辑、FK/IK、骑乘/轮轴/姿势、静态旁路、绑前确认门禁均未改动。
- **阈值**：未删除、跳过、xfail 或降低任何既有测试、质量阈值（握点 1mm、切换连续性、脱手 ≥0.2m、13/13 帧烘焙误差 ≤1e-4、形变/时长/全片段覆盖等均保持）。
- **缓存行为**：同一源、同一参数、源事件未变 → 仍 `cache_hit=true`（不新增版本）；源事件任意新增/修改/删除 → 不再命中旧版本，重新执行并发布携带当前事件的新版本。`ACTION_ALGORITHM=apply-actions-v3`、`EQUIPMENT_ALGORITHM=apply-equipment-v3-preserve` 与规则版本 v3 使批次 5 之前/之中的旧缓存不可复用；旧版本仍作为历史保留、不被改写，由 `history_inventory` 只读标为 `recheck_required`。
- **历史清单**：`history_inventory.inventory_workspace()` 仍只读（SQLite `mode=ro&immutable=1` + `query_only`），不写 DB/不重写 GLB；新增证据检查不改变导入版（`operation=import`）判定，只对 `actions/action/equip` 派生版本生效。

## 6. 未验证项与残余风险

- **缺样阻塞**：真实独立剑/盾/剑鞘/独立体型/宽衣农民等授权样本仍缺样；0.72 副本仅尺度验证，不冒充独立人体；独立剑鞘网格/正式美术握持未验收。
- **基础/占位质量**：12 个动作仍全部 `basic_placeholder`；脚滑无批准硬阈值；60Hz 插值握点漂移保留为占位质量局限，不宣称正式美术握持达标。
- **未实机**：Blender 4.3.2（环境矩阵阻断，不为 4.3.2 开发兼容）、Linux/Godot 4.7.2；未调用收费 API、未上传资产、未安装 TRELLIS.2；未做长时大批量压测、正式复杂美术人工验收、Tauri 原生逐按钮验收；对外分发/公证暂缓。
- **残余风险**：`equip` cache-hit 补拷按源 manifest 声明的 actions（缺声明时回退 inspection/GLB）确定范围，若源 manifest 与 GLB 片段清单本身不一致属上游数据损坏（由既有 manifest 一致性门禁拦截），本批未额外为损坏 manifest 增加新语义。历史版本只读清单列出需复验，但不会自动重跑。
- **声明**：等待监督方基于新冻结快照独立复验后决定是否关闭 R11-B5-01 / R11-B5-02 与批次 5；本批不进入批次 6。
