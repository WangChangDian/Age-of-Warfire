# Warfire Asset Studio V1.0 · QA 与验收结果

> 逐项工作副本：`docs/warfire_asset_studio/acceptance_results.csv`（原约束文件 `WarfireAssetStudio/ui/checks/acceptance.csv` 与 `docs/04_QA.csv` 保持只读）。以下状态只基于实际执行证据，不用界面存在代替功能通过。
>
> **当前状态（2026-12-27，第六轮 R6-01 / R5-01 残余整改中 / 待复验）**：监督方第六轮独立复验确认 R5-02～R5-08、R5-10、R5-11 与 R4-01～R4-05 通过（R5-09 本机路径通过、真实 4.3.2 跨版本实机未验证）；唯一未关闭 S1 为多组 `JOINTS_n/WEIGHTS_n` 被静默忽略的 R6-01（R5-01 残余）。R5-01/R6-01 均标记为**整改中/待复验**，不得写“完成/关闭”，等待监督方新冻结快照独立复验；未 commit/push，开发自测不替代监督签收。第四轮/第五轮历史结论仅作历史记录。

- **第六轮 R6-01 开发自测（待监督独立复验）**：采用方案 A 显式拒绝任意 `JOINTS_n/WEIGHTS_n`（n≥1）额外影响集；`glb_inspect.py` 增加多组配对/VEC4/类型与 normalized/数量/有限性/0..1/跨组归一化/非零权重重复关节/绑定 skin 局部索引校验与定位诊断，`has_skin=false`、`rig_ok=false`，`rig.rule_version=skin-binding-v3`；`pipeline.py` 的 `TOOLCHAIN_SIGNATURE` 升为 `was-p2-blender53-godot48-r6` 定向失效旧 r5 缓存。新增 8 项回归，修复前 `FAILED (failures=12)`、修复后 `Ran 8 tests in 1.483s OK`；完整后端 **159/159 OK（300.746s）**（原151全部保留，含真实 Blender 5.3.1 + Godot 4.8 正例与用户 `textured_mesh.glb`/`white_mesh.glb`）；监督探针 `/tmp` 同源复跑两变体均 `inspect.ok=false`、`has_skin=false`、导入 HTTP 400、`unexpected_acceptance=false`（`invalid_joint_references=4089` 且报 `JOINTS_1[0]=255`）；真实 Chrome 导出 UI 回归 **13/13 PASS**。R6 源码已重建/安装 App：`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格签名，源码/Release/安装包后端 30/30 一致。R6-01/R5-01 仍为**整改中/待复验**。
- **第五轮最终开发自测（历史，2026-12-26）**：完整后端 **151/151 OK（377.013s）**（原100全部保留）；前端 typecheck/Vite build、Rust 8/8、真实128px `UI_SMOKE_OK` 18图/0错误、`FRONTEND_REMEDIATION_UI_OK`、`GENERATION_UI_REGRESSION_OK`、`A11Y_UI_OK`、`ROUND5_EXPORT_UI_OK` 13/13、`ROUND5_LIFECYCLE_UI_OK` 6/6、P0完整性/形变、R5渲染17/17、P5真实Blender/Godot、真实 `textured_mesh.glb` 绑定/发布、安装器19/19+7/7、SBOM内部安全46 checks均通过。当时包 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90274433`；该结果为第五轮历史自测，其中除 R5-01 外已由监督方第六轮独立复验通过，R5-01 残余见 R6-01。

## 第三轮开发方隔离自测证据（2026-12-26；R4 已复验核心通过）

- 后端全量：隔离副本 `/tmp/was_round3_isolated_20261226_a` 中 `scripts/run_tests.sh` → **100/100 OK（198.737s）** + Vue typecheck/Vite build；覆盖 P1 9、P2 7、P3 6、P4 12、P5 11、P6 4、Round2 13、Round3 8 与监督/工具/恢复回归。
- 真实浏览器冒烟：`tests/ui_smoke.py` → `UI_SMOKE_OK`，18 张截图，浏览器错误 0。
- 前端整改专项：`tests/frontend_remediation_ui.py` → `FRONTEND_REMEDIATION_UI_OK`，480px 13 路由；pre-reload 渲染循环 93/93 最终 0、音频 1/1、blob 3 活跃、disposedModels=35、compare_perf_paused_keyboard=true、Settings recheck 500 不报成功、浏览器错误 0。
- Generation 专项：`tests/generation_ui_regression.py` → `GENERATION_UI_REGRESSION_OK`，5 张截图，providers/groups 初始化门禁、上传无部分组、拆并锁绕过拒绝、`created_model_id=ark_hyper3d`、0 错误。
- P6 专项：`tests/p6_remediation_ui.py` **连续 4/4**（每次全新临时 workspace/chrome profile，各 6 张截图、0 浏览器错误）；`footman` 始终 2 refs、`footman 拆分` 最终 0 refs；修复/权重/收剑/拼版/四窗全部通过。
- 内存/性能：`tests/memory_probe.py` → `MEMORY_PROBE_OK`（5 标签×20 切换，JS 堆 10,252,536→10,565,608 B，增长 313,072 B/最大 316,204 B；Chrome RSS 1163.72→1168.03 MB、后端 67.14→67.16 MB；切换平均 12.71ms/最大 22.06ms；RAF 65/65 最终 0、blob 5/5、0 错误）；`tests/performance_probe.py` → startup 0.197s、inspect 0.036s、rig 4.478s、actions 4.673s、8×12×2ch 渲染 15.363s、compose 3.397s、峰值 RSS 80.6MB，四状态 passed。
- 可访问性：`tests/a11y_ui.py` → `A11Y_UI_OK`；浅/深语义对比、模态焦点陷阱/inert/恢复、F/Space/`?`/Esc（输入框排除）、Toast 焦点恢复、移动抽屉 48px 命中、Compare 键盘切窗、Tasks 图标/键盘/ARIA、合法 tab 语义全部通过，浏览器错误 0。
- 监督定向/对抗探针：**9/9 PASS**（旧 8 个 + `round3_render_cache_bypass_probe.py`）；Cargo 许可回归 **16/16**（377/377 crate resolved、missing=0、SBOM 514 包）；安装回滚故障注入 **7/7**；源码/包同步自测 **4/4** 且主工作区/隔离副本均 **30/30** 文件 SHA-256 一致。
- 可安装包：`apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`（**85.16 MiB / 磁盘 92M**，2382 文件/98 Mach-O/514 SBOM packages/377 Cargo crates，613 许可文件 + 36 metadata 记录；严格 `codesign --verify --deep --strict`、迁移启动冒烟、`package_verify --smoke`、安装副本验签与安装回滚通过；已安装到 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`）。

## docs/04_QA.csv 逐项结论

| 编号 | 状态 | 实际与证据 |
|---|---|---|
| 01 离线启动/无云请求 | 通过 | 本地模拟默认关闭外联；UI smoke、后端测试均未发出真实云请求；`paid_cloud_enabled=false`。 |
| 02 UniRig/Kimodo 禁用 + 本地回退 | 通过 | 环境探针诚实显示 blocked/not_configured；模板 + Blender 自动权重可用；P1 environment 测试。 |
| 03 静态人偶绑定/屈肘/Godot | 通过 | P1 端到端 18 骨/18 bind/65°±0.5°；Godot 4.8 真实导入。 |
| 04 已有动画 GLB 复用 | 通过 | P1 既有绑定字节保持/贴图/动画验证；`test_textured_existing_animation_keeps_bytes_and_skips_rebind`。 |
| 05 静态建筑旁路 | 通过 | `static_export` 跳过绑骨/动作并 1 方向 1 帧；P1/P3 测试。 |
| 06 取消修复后重启 | 通过 | 中断任务启动标记 `interrupted`，重新排队复用检查点不重复发布；P1 restart 测试。 |
| 07 运行中中断恢复 | 通过 | `test_restart_retry_resumes_checkpoint_and_does_not_duplicate_version`。 |
| 08 批次 6/5/3/2/1 | 通过 | `test_batch_fixture_counts_exclusion_overrides_and_row_round`，忽略 fixture.expected 计算。 |
| 09 排除罗马剑士后切模板 | 通过 | 同测试：排除保持且配置指纹按预期变化。 |
| 10 只改华夏剑士武器 | 通过 | 同测试：仅该行指纹变化，其余行不变，不新增绑骨写入。 |
| 11 玛雅战士补盾只处理该行 | 通过（派生快照） | `row-rounds` 生成单行新快照并重新预检；原批次不变。 |
| 12 只勾动作且无骨架 | 通过 | 行状态 blocked/missing_rig_for_downstream；不会偷偷绑骨。 |
| 13 手腕/收剑/挂点切换 | 通过 | 装备 100% 跟随检查与 `socket_switch` 事件既有通过；新增 `draw_weapon` 固定辅助骨逐帧烘焙，其他动作继续跟手、切换帧保持世界姿态、随后对齐 `sheath.R`；真实 Blender 重导入切换帧矩阵误差约 5×10⁻⁷，Godot 与浏览器候选预览/发布通过。 |
| 14 96 帧双通道/锚点 | 通过 | P3 后端测试 8×12 基础帧 + 8×12 遮罩；最小遮罩 IoU≥0.90，统一锚点 56/56（64px 测试）或共享质量门禁。 |
| 15 只改音效不重渲染 | 通过 | P3 测试：manifest 事件/音效更新，atlas/mask SHA 不变。 |
| 16 八阵营色共享图集 | 通过 | Godot 验收 8 色只改 shader uniform，共享图集资源不变。 |
| 17 TRELLIS 多图/提示词阻止 | 通过 | P4 契约测试：阻止并保留草稿；切换模型后草稿仍在。 |
| 18 双击/提交超时 | 通过（模拟） | 幂等键返回同批次；模拟超时进入 unknown，`submit_count==1`，不重发。 |
| 19 已获远端 ID 后重启 | 通过（模拟） | 新 transport 只查询/下载，`submit_count==0`。 |
| 20 未授权后处理/外传拒绝 | 通过（契约/模拟） | 仅静态建模操作可路由；下游操作无入口；测试无真实网络请求。 |
| 21 真实单件付费调用 | 未实测/待授权 | 按成本约束开发/自动测试禁止真实请求。Ark 已收紧为仅参考图→静态 GLB（纯文字拒绝），完成请求体/HTTPS 参考图 URL 安全下载/固定查询源/安全下载无网络回归与凭据不落盘检查；live 请求优先使用原始 HTTPS `image_url`。真实单件与本地上传 `data:` 图片兼容性仍未实测。 |
| 22 骑手切换三载体 + 容量 | 通过 | P5 测试同一骑手创建马/象/车组合，第三乘员拒绝，根运动抑制；双人战车合成 Godot 通过。 |
| 23 后台标签与恢复 | 通过（第三轮自测/待复验） | 关闭标签精确 prune KeepAlive 与 bitmap/undo/audio/object URL；失活停 RAF/音频并释放资源。隔离副本 `memory_probe.py` 5 标签×20 次：JS 堆 +313,072 bytes（最大 316,204）、Chrome 进程组 1163.72→1168.03 MB、后端 67.14→67.16 MB、切换平均 12.71ms/最大 22.06ms、RAF 65/65 最终 0、blob 5/5、浏览器错误 0。 |
| 24 13 页逐图/三尺寸 | 部分通过 | 13 页真实截图与 1280/1440/1920 溢出检查通过；部分高级交互仍为部分实现，人工逐像素美术确认待负责人。 |
| 25 离线安装/旧项目副本 | 部分通过 | Release App 已安装到 `~/Applications`，包内资源启动路径已实测；旧重型栈数据按前期清理决策未迁移。 |

## ui/checks/acceptance.csv 逐项

> **历史台账警告（2026-12-26 第三轮复验）**：`acceptance_results.csv` 的 54 行是首轮验收历史快照（当时把原 7 个部分通过项补为通过）；后续监督复验发现 WAS/SUP2 与 R3-01–13 多处残余/新缺口，因此“54 行全部通过”的结论已被推翻，**禁止作为当前签收依据**。当前事实以本页顶部第三轮隔离复验与 `.development/TEST_RESULTS.md` 为准；待监督独立复验后重新更新逐项台账。

1. **P4 真实付费单件（WAS-021 对应）**：开发/自动测试未发起真实计费请求；Ark 请求体、固定查询源、安全下载与纯文字拒绝已离线验证，本地模拟与双层闸门通过；真实 `data:` 图片上传兼容性待用户在界面主动确认后验收。
2. **正式复杂美术与人工审核**：四足/战象/战车使用明确标记的 `development_fixture` 夹具验证，不用作正式美术；所有样例 `formal_gameplay_asset=false`、人工美术审核 pending，未进入正式 Godot 游戏资源目录。
3. **Tauri 桌面窗口人工验收**：上述新功能已在真实 Chrome + 同一构建/API 链路逐项验证；Tauri `WKWebView` 原生文件夹选择器、关闭弹窗及逐按钮桌面人工体验仍待负责人验收。
4. **性能边界**：Apple Silicon 使用统一内存，本次已实测 JS 堆、Chrome/后端进程组 RSS、切换延迟、四窗 60fps 与生命周期；Chrome 沙箱不暴露独立 GPU 显存分配，长时间浸泡与 Retina 2× 全页压力仍未测量。
5. **监督状态**：当前为第六轮 R6-01（R5-01 残余）整改中/待监督独立复验；R6-01 与 R5-01 均不得写“完成/关闭”。监督方第六轮独立复验已确认 R5-02～R5-08、R5-10、R5-11 及 R4-01～R4-05 通过（R5-09 本机路径通过、真实 4.3.2 跨版本实机未验证），开发方不自行关闭；第四轮/第五轮结论仅为历史时点。方案 A 不支持多组蒙皮影响，数值合法多组也显式拒绝；真实付费、正式复杂美术、真实 4.3.2 跨版本与人工桌面验收仍未测，ad-hoc 包仅本机内部使用。
