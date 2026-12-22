# tools/blender_capability（BLD-CAP-01 / BLD-CAP-02）

> 状态：**IN_REVIEW**；仅文本脚本、清单与结论，不包含任何二进制、依赖、插件或权重；不接入产品/内容包/Godot，不修改 ADR/A/B/C/UNSET/`art_assets/**`/`temperate_v1`。
> 本目录记录 Blender 5.3.1 实际自动化能力矩阵（20 项，全部实际执行）、Blender MCP 候选评估/隔离 10 项验证（U-D4 已授权），以及 BLD-CAP-03 的 AI 多模态视觉闭环与本地 Image-to-3D 可行性（U-D5 已授权）。

## 1. 目录内容

| 文件 | 说明 |
|---|---|
| `MATRIX.md` | BLD-CAP-01 20 项能力矩阵（5 类归类、统计、逐项命令/退出码/耗时/日志/证据/限制、P0/P1 生产结论） |
| `capability_matrix.json` | 矩阵机器可读快照（与证据目录 `capability_matrix.json` 一致） |
| `MCP_REVIEW.md` | BLD-CAP-02 候选评估（`ahujasid/mcp-for-blender` 2.7.0 与 `EL4CTEO/rust-blender-mcp` 0.6.0）、隔离安装/监听/权限/10 项验证与卸载记录 |
| `BLENDER_PIPELINE_RECOMMENDATION.md` | 结论：主批处理继续 Blender CLI+bpy+Geometry/Shader Nodes+现有 addon；MCP/UI 仅候选辅助 |
| `scripts/capability_probe.py` | Blender 内部执行的 1–19 项能力探针（含失败步骤如实记录） |
| `scripts/capability_ui_probe.py` | GUI 模式探针（第 8 项 GUI 雕刻笔刷、第 20 项脚本注入/事件模拟，定时器自动退出） |
| `scripts/run_capability_matrix.py` | 编排 19 个 headless 探针 + 2 个 GUI 探针，写 `logs/` 与 `capability_matrix.json` |
| `scripts/mcp_validation.py` | 隔离启动 `rust-blender-mcp 0.6.0` 并执行 10 项验证（可选 `--uninstall` 完整清理） |
| `VISUAL_LOOP.md` | BLD-CAP-03 AI 视觉反馈闭环：5 张 R3 只读图真实多模态审计 + CAP 沙盒 before/round1/after 两轮迭代与证据 |
| `IMAGE_TO_3D_FEASIBILITY.md` | BLD-CAP-03 本地开源 Image-to-3D 评估（TripoSR 实测 / Shap-E 元数据）+ 安装/权重校验/兼容补丁/Blender 导入/清理记录 |
| `scripts/visual_loop_sandbox.py` | CAP 独立程序化古埃及守卫/神龛/棕榈沙盒场景（`before/round1/after` profile；不触及 R3 证据/资产） |
| `scripts/triposr_local_run.py` | TripoSR 本地隔离推理脚本（MPS/CPU，导出 OBJ/GLB/指标；不上传） |
| `scripts/triposr_blender_import_check.py` | Blender 5.3.1 导入 TripoSR OBJ/GLB、减面/自动权重测试与预览渲染 |

证据目录：`~/.warfire/smoke/m1-blender-capability-20261222/`
- `logs/01..20_*.log`、`logs/matrix_orchestrator.log`
- `matrix/`（.blend、渲染/烘焙/导出产物、UI 探针结果）
- `capability_matrix.json`
- `mcp/evidence/`（`validation_results.json`、`validation.log`、`install_manifest.json`、`cleanup.json`、`mcp_render_96.png`、`mcp_render_returned_preview.jpg`、`mcp_protocol.jsonl`、`github/*.json`）
- `mcp/logs/01..10_*.log`
- `visual_loop/`（`renders/`、`before_after_comparison.png`、`input_images.json`、`render_stats.json`、`modifications.json`、round1/2 文档、`logs/`）
- `image_to_3d/`（`inputs/`、`outputs/run_ref_town_center_mps_128/` OBJ/GLB/预览/指标、`logs/`、`install_manifest.json`、`cleanup.json`、`tools/` 兼容 patch/源码参考）
- `home/`（隔离 `BLENDER_USER_CONFIG`/`BLENDER_USER_SCRIPTS`/`BLENDER_USER_EXTENSIONS`）

## 2. 环境要求与边界

- Blender：`/Applications/Blender.app/Contents/MacOS/Blender`（**5.3.1** arm64；不在全局 PATH，一律绝对路径调用），内置 Python 3.13.13 + NumPy 2.3.4。
- 验证执行脚本：`/usr/bin/python3`（3.9.6）；矩阵探针在 Blender 内置 Python 中执行。
- 隔离要求：所有 Blender 调用设置独立 `BLENDER_USER_CONFIG` / `BLENDER_USER_SCRIPTS` / `BLENDER_USER_EXTENSIONS`（指向证据目录 `home/` 或 `~/.warfire/env/.../blender_*`）；不修改全局 `~/Library/Application Support/Blender`、系统 Python 或全局 PATH/npm。
- 不把 `.blend`、渲染图、导出文件、MCP 二进制/依赖提交 Git；证据仅保存在本机 smoke 目录。
- MCP 验证仅在 `127.0.0.1` 回环或无 TCP 的 unix pipe 上运行；禁止 `0.0.0.0`/公网/防火墙开放；完成后停止服务并卸载。

## 3. 复现命令

### 3.1 重新执行 20 项能力矩阵

```bash
EVID="$HOME/.warfire/smoke/m1-blender-capability-20261222"
/usr/bin/python3 tools/blender_capability/scripts/run_capability_matrix.py \
  --evidence-dir "$EVID"
```

输出：`$EVID/logs/01_headless.log` … `logs/20_gui_inject_eventsim.log`（另保留 `20_gui_inject_no_eventsim.log` 失败日志与 `20_osascript_probe.log`）、`$EVID/capability_matrix.json`、`tools/blender_capability/capability_matrix.json`。
`MATRIX.md` 为本次实际执行结果的人工整理结论；重跑后如数字变化请同步更新。

### 3.2 复现 MCP 隔离验证（可选；需重新安装固定版本）

> 本次验证完成后已卸载：`~/.warfire/env/rust-blender-mcp-0.6.0` 与 `~/.warfire/env` 已删除，`~/.warfire/smoke/m1-blender-capability-20261222/mcp/home` 已删除。**仓库和证据目录不含可执行二进制**；如需重跑，必须自行重新下载并校验固定版本，不要从未知来源获取插件。

固定版本：`EL4CTEO/rust-blender-mcp` **v0.6.0**（tag commit `5eea21104a68ec7e6d10d7f17fa48698a03ed24a`，Apache-2.0）。官方 npm registry tarball（校验值见 `mcp/evidence/install_manifest.json`）：
- `https://registry.npmjs.org/@el4cteo/rust-blender-mcp/-/rust-blender-mcp-0.6.0.tgz`（SHA-256 `346d4eb90ccd041981000761eac68bccba24b8cee2c70279eabb37ab2f62c1e2`）
- `https://registry.npmjs.org/@el4cteo/rust-blender-mcp-darwin-arm64/-/rust-blender-mcp-darwin-arm64-0.6.0.tgz`（SHA-256 `d864f72cca3897f3f92a0260ebc8f291f489bbc5fe34cb9baa7fb1715022ca0e`）

隔离安装到 `~/.warfire/env/rust-blender-mcp-0.6.0/`（`bin/rust-blender-mcp`、`bin/libbmcp_bridge.dylib`、`blender_config/`、`blender_scripts/`、`blender_extensions/`、`LICENSE` 等）后：

```bash
EVID="$HOME/.warfire/smoke/m1-blender-capability-20261222"
/usr/bin/python3 tools/blender_capability/scripts/mcp_validation.py \
  --evidence-dir "$EVID" \
  --env-dir "$HOME/.warfire/env/rust-blender-mcp-0.6.0" \
  --blender "/Applications/Blender.app/Contents/MacOS/Blender" \
  --uninstall
```

`--uninstall` 会在检查完成后删除隔离 env、隔离 HOME/bridge 缓存并验证无残留进程/端口；不加该参数则保留隔离 env 供调试（仍关闭本次启动的 Blender/server）。
注意：`mcp_validation.py` 第 2 项用 `lsof` 验证 `127.0.0.1:19876` 回环监听；本机 macOS 27.2.1 的 `netstat -an -f inet` 未返回 IPv4 行（日志已保留，不作为唯一监听证据）。第 6 项渲染返回的是 `image/jpeg` 预览（内容已保存并校验 96×96），输出文件本身是 96×96 PNG。

## 4. 关键结果摘要（详见 MATRIX.md / MCP_REVIEW.md）

- 能力矩阵：**20 项**；`HEADLESS_FULL=14`、`HEADLESS_PARTIAL=4`（9/11/13/18）、`UI_CONTEXT_REQUIRED=2`（8/20）、`EXTRA_PLUGIN_OR_TOOL_REQUIRED=0`、`UNVERIFIABLE=0`。
- 失败/部分日志保留：`logs/08_sculpt_headless.log`、`logs/11_animation.log`、`logs/18_asset_library_export.log`、`logs/20_gui_inject_no_eventsim.log`；未伪造成功。
- MCP：`MCP VALIDATION 10/10 passed (uninstall=True)`；实际监听 `Blender ... TCP 127.0.0.1:19876 (LISTEN)`；guarded exec 拦截文件/子进程；卸载后 `~/.warfire/env` 不存在、无 `bmcp_bridge`/`rust-blender-mcp` 进程、无 19876 监听；全局 Blender 配置未改。
- BLD-CAP-03（[VISUAL_LOOP.md](VISUAL_LOOP.md)、[IMAGE_TO_3D_FEASIBILITY.md](IMAGE_TO_3D_FEASIBILITY.md)）：AI 视觉闭环完成两轮 CAP 沙盒迭代（真实多模态读图，仅评审辅助，不替代负责人验收）；TripoSR 隔离实测 MPS 6.089s/14,002 顶点/27,880 三角面（无 UV/非水密/9 分量/粗糙），OBJ/GLB 可导入 Blender 5.3.1，**仅技术可行性、不满足 P0 生产要求**；Shap-E 仅元数据评估；验证后隔离 env/权重/依赖已清理（`~/.warfire/env` 当前不存在）。状态 **IN_REVIEW**；不宣称 P0 视觉验收通过、不冻结风格、不批量生产；未运行 `tools/ci.sh --full`。
