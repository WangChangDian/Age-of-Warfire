# Warfire Asset Studio · 开发反馈进度

> 本文件由开发执行方维护，不替代监督者目录 `.supervision/`，也不由开发方关闭监督问题。
> 最近更新：2026-12-26（监督者第四轮独立复验确认本机内部 V1.0 主流程验收通过、无剩余 S0/S1，R3-01/02/03 已关闭；R4-01～R4-06 为非阻断 S2/S3 加固项，真实付费与正式复杂美术等边界仍未测）

## 当前阶段（核心内部验收已通过；后续按 R4-01～R4-06 做非阻断生产加固）

- **监督状态（第四轮，2026-12-26 16:59 冻结）**：`.supervision/ROUND4_REPORT.md` 确认监督者独立复验判定 **本机内部 V1.0 主流程验收通过、未发现剩余 S0/S1**；R3-01、R3-02、R3-03 已由监督方独立复验关闭。`ROUND4_ISSUES.md` 中 R4-01～R4-06 为非阻断 S2/S3 加固项，当前未宣称已修复。真实付费、正式复杂美术等边界仍未测。开发方未修改 `.supervision/`；本次交付已本地提交、尚未 push。
- **第三轮交付时点记录（历史）**：R3-01～R3-13 的代码整改、隔离副本 100/100 与交付包哈希证据如下；其中三个 S1 后来由第四轮独立复验关闭。
- **R3-01 交付一致性**：最终所有代码修改后重新执行 `build_app.sh release` 与 `install_app.sh`；工作树后端 30 个文件与 Release `.app`、`~/Applications/Warfire Asset Studio.app` **逐文件 SHA-256 全部一致**（`generation.py` 为 `402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`）。
- **R3-02 安装回滚**：`install_app.sh` 的 rollback/trap 仅在已备份时移动/恢复旧 App；`ditto`/staging `codesign`/staging `package_verify` 失败绝不触碰旧 App，替换后 rename/最终 `codesign`/最终 `package_verify` 失败恢复旧版；7 个故障注入用例全过。
- **R3-03 渲染缓存**：缓存命中前校验 record 状态、manifest schema/source/action/profile/quality/godot、atlas/mask/frames/events/sounds/files 路径边界/存在/SHA-256/bytes 与帧完整性；篡改后淘汰旧缓存并重渲染。
- **R3-04 P3 编辑**：时间轴修改后重跑真实 Godot 事件/音频验收；遮罩编辑先 staging 重建/质量校验/Godot，再目录原子替换，失败保留原产物并写 `edit_audit.jsonl`；时间轴/遮罩共用可重入 `render_edit_lock`。
- **R3-05 P5 骑乘**：pose 枚举校验并实际写入动画；vehicle/chariot 在 profile 注册和组合阶段均禁止空 wheels；轮轴验证轴向量/方向/滚动比/左右同步/同动作；组合创建/发布与 job 事务化。
- **R3-06 P6 上传竞态**：Generation 上传/分组以 staging 计数与 `data-upload-busy`/`data-generation-ready`/`data-operation-state` 等可观察完成态更新；p6 测试等待 `footman` 2 refs + 空闲态，隔离副本连续 4/4 通过。
- **R3-07 发布并发**：per-asset 可重入文件锁 + pointer CAS；`_write_json` 唯一临时文件 + 文件/目录 fsync；aborted outbox 禁止重启自动发布；并发交错与两次 reconcile 回归通过。
- **R3-08 Action 缓存**：查缓存前计算并纳入 `manual_ids`、`source_actions` 与 `source_action_metadata`，缓存命中前校验 manifest 的动作保护逻辑。
- **R3-09 外部装备/Manifest/glTF**：外部装备显式新 `glb_path` 不继承旧 hash，旧 `id` 别名保留持久化依赖；派生 manifest 强制 `version`/`asset_id`/`operation`/`inspection.rig`/顶层 `rig.bones`/`files[].bytes` 类型与 `assembly`↔`files` 交叉校验；glTF 扩展索引（textures 扩展、Draco、materials_variants、GPU instancing、lights）全量校验，损坏统一映射为 `manifest_corrupt`。
- **R3-10 模板音效**：`/api/sounds`、timeline sound library、渲染打包统一 `db.sync_template_library`；渲染音效复用 `_build_sound_entries`，缺失/未知/非法音效硬失败。
- **R3-11 Cargo SBOM**：`cargo fetch --locked` 补齐锁定缓存；377/377 Cargo crate 均有有效许可声明（生成 613 个许可文件与 36 个 metadata 记录）；SBOM 共 514 包，Cargo 包无 `NOASSERTION`；`package_verify.py` 对 Cargo NOASSERTION、空 `licenses/rust` 或缺失 crate 许可阻断。
- **R3-12 前端生命周期/竞态**：关闭标签精确 prune KeepAlive 实例与 bitmap/undo/audio/object URL；TeamColor saving 禁 Undo/Redo 且保存不覆盖撤销；Generation providers/groups 初始化与拆并锁定；Tasks/Animation await 后续体 active/epoch 守卫；GlbViewer 空 URL 停 RAF；Compare 键盘切窗；移动抽屉 inert/焦点、48dp、Toast 焦点恢复、TeamColor modal Ctrl+Z 排除、Settings recheck 失败不再报刷新成功。
- **R3-13 子进程环境**：`subprocess_env.py` extra 过滤统一拒绝 `*_KEY`/`*_TOKEN`/`VITE_*`（含 `FAL_KEY`）。
- **S3/文档同步**：进度文档原先写 85 项、监督复验时 discover 为 86 项，本批新增 Round3 回归后当前隔离副本实际为 **100/100**；同步 85.16 MiB/92M 最终包、Cargo 许可、P3/P5/发布/缓存语义与未执行边界，不把监督问题写成已完成。

## 第三轮最终隔离复验（2026-12-26）

隔离副本：`/tmp/was_round3_isolated_20261226_a`（从当前工作树复制 apps/WarfireAssetStudio/tools/docs，排除 `.git/node_modules/target/.venv/build/game/art_assets`；副本内新建 CPython 3.13.16 venv、安装 requirements.lock、在 frontend 目录 `npm ci`）。

| 门禁 | 真实结果 |
|---|---|
| 后端全量 unittest | **100/100 OK（198.737s）**；含 P1 9、P2 7、P3 6、P4 12、P5 11、P6 4、Round2 13、Round3 8 等 |
| 前端 typecheck + build | **PASS**（Vite built in **962ms**；仅既有 GlbViewer 690KB chunk 警告） |
| Rust/Tauri | **8/8 PASS** |
| 监督探针 | **9/9 PASS**（旧 8 个 + `round3_render_cache_bypass_probe.py`） |
| Cargo SBOM 许可 | `package_sbom_licenses.py` **16/16 PASS**：resolved=377/377、missing=0；构建生成 377 crate、613 个许可文件与 36 个 metadata 记录；SBOM 514 包 |
| 安装回滚故障注入 | `package_install_rollback.py` **7/7 PASS**：ditto/staging codesign/staging verify/rename/final codesign/final verify 均保留旧 App；成功安装保留 `.previous`、无 staging |
| UI smoke | **UI_SMOKE_OK**：18 张截图，0 浏览器错误 |
| frontend remediation | **FRONTEND_REMEDIATION_UI_OK**：480px 13 路由；pre-reload 渲染循环 93/93、最终 0、音频 1/1、blob 3 活跃、disposedModels=35、compare_perf_paused_keyboard=true、0 错误 |
| Generation 专项 | **GENERATION_UI_REGRESSION_OK**：5 张截图、providers/groups 初始化门禁、上传无部分组、拆并锁绕过拒绝、0 错误 |
| P6 remediation ×4 | **4/4 PASS**：每次全新临时 workspace/chrome profile，各 6 张截图、0 错误；`footman` 均为 2 refs，`footman 拆分` 最终 0 refs |
| a11y | **A11Y_UI_OK**：浅/深语义对比、焦点/inert、快捷键、Toast 焦点恢复、移动抽屉 48dp、Compare 键盘、Tasks/ARIA 全通过，0 错误 |
| memory probe | **MEMORY_PROBE_OK**：5 标签×20；堆 +313,072 B（max 316,204）；Chrome RSS 1163.72→1168.03 MB、后端 67.14→67.16 MB；切换平均 12.71ms/max 22.06ms；RAF 65/65 最终 0；blob 5/5；0 错误 |
| performance probe | **PASS**：startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 15.363s、compose 3.397s、峰值 RSS 80.6MB |
| 隔离副本 Release | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM packages、377 Cargo crates；bytes=90,271,920；严格 `codesign`、`WAS_RELOCATED_SMOKE_OK`、安装副本验签全部通过 |
| 主工作区 Release/安装 | **85.16 MiB / 磁盘 92M**；2382 files、98 Mach-O、514 SBOM、377 Cargo crates；bytes=90,272,106；严格 codesign、迁移启动、`~/Applications` 安装与安装副本验签均通过，保留 `.previous` |
| R3-01 源码/包哈希 | `tests/package_source_sync.py` 自测 4/4；主工作区与隔离副本均为 **30/30 全匹配**（工作树 ↔ Release `.app` ↔ 安装 App），missing/extra/mismatch 均为空；`generation.py` SHA-256 `402dd04d…d3888e5` |
| 主工作区最终复核 | 当前工作树 `scripts/run_tests.sh` → **100/100 OK（201.097s）** + 前端 build 953ms；同参数监督探针 **9/9 PASS**；源码同步自测 4/4 且主/隔离均 30/30 | 开发方复核记录；监督者第四轮独立复验确认核心通过，R4 S2/S3 另行加固 |
| 进程/端口清理 | `package_cleanup.py --all --verify-none` → found=0/residual=0；目标端口与 PPID=1 Python 无残留 |

## 仍未执行 / 待验收（不得写作已完成）

1. 监督者第四轮已确认核心内部验收通过并关闭 R3-01/02/03；R4-01～R4-06 作为非阻断 S2/S3 生产级加固项留待后续。
2. 真实 Ark/fal 付费单件调用（仅离线契约、模拟传输与闸门；开发/自动测试未发出真实计费请求）。
3. 真实复杂资产（四足/骑乘/战象/战车/机械正式 GLB）与人工美术审核；样例 `formal_gameplay_asset=false`。
4. Tauri 原生桌面窗口人工逐项体验与安装版 GUI 人工验收。
5. 长时间内存浸泡、Retina 2× 全页压力与 GPU 独立显存测量。
