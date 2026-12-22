# BLD-CAP 结论：Blender 美术生产管线建议（IN_REVIEW）

> 依据：[MATRIX.md](MATRIX.md)（20 项实际执行，14 `HEADLESS_FULL` / 4 `HEADLESS_PARTIAL` / 2 `UI_CONTEXT_REQUIRED` / 0 `EXTRA_PLUGIN_OR_TOOL_REQUIRED` / 0 `UNVERIFIABLE`）、[MCP_REVIEW.md](MCP_REVIEW.md)（2 候选评估；`rust-blender-mcp 0.6.0` 隔离 10/10 PASS 后卸载）、ADR-0019、A §11、P13、`tools/art_pipeline/README.md`。

## 1. 结论（主批处理路线不变）

**主批处理继续采用 Blender CLI + bpy 脚本（headless）+ Geometry Nodes / Shader Nodes + 现有 `tools/art_pipeline` 脚本/Validator。**

- 20 项能力中 **14 项 `HEADLESS_FULL`**：Headless/bpy、基础网格曲线、BMesh、Boolean/Solidify/Bevel/Subsurf/Decimate/Remesh(Voxel)、Geometry Nodes 创建与 bake、Principled/程序化/图像/凹凸/粗糙度 Shader、UV 展开打包、Armature/自动权重/蒙皮、布料/物理/毛发/粒子模拟、灯光/World/AgX、正交相机标定（121 点最大误差 0.000284 px）、Eevee/Cycles 透明/降噪/批渲染、Normal/AO/Diffuse 烘焙、图像后处理/图集/并排对比。
- **4 项 `HEADLESS_PARTIAL`**（P0/P1 可自动化但必须保留人工/补充环节）：
  1. 重拓扑/减面/体素融合（第 9 项）：Decimate、Voxel Remesh、QuadriFlow 均无头成功且非流形边 0，但 **Voxel Remesh 后 UV 图层丢失**，拓扑流/剪影/UV 质量需人工复核 → 自动生成 LOD/粗模可用，不能自动宣称生产级重拓扑完成。
  2. Action/关键帧/姿态库/NLA（第 11 项）：关键帧、层化 F-curves（Blender 5.3 `Action.layers/strips/channelbags`，旧 `Action.fcurves` 已移除）、asset_mark 姿态库元数据、NLA strip 均无头可用；legacy `poselib.new` 不存在，`poselib.apply_pose_asset` 需资产浏览器上下文（headless 报 `No asset in context`）→ 姿态库创建/数据绑定可脚本化，交互式应用留 GUI/资产浏览器。
  3. 曲线/毛发曲线转网格及导出（第 13 项）：Bezier 带 bevel 曲线转网格（104 verts/96 polys）并导出 GLB/FBX/OBJ 成功；`bpy.data.hair_curves` 直接转 Mesh 仅得边/点几何（50 verts/0 polys，GLB 184 bytes），不是成品发束管面 → 生产发束需额外 Curve-to-Mesh/Geometry Nodes 或独立工具处理。
  4. Asset append/link/Asset Library + 导出（第 18 项）：asset_mark、源 `.blend`、append/link、GLB/FBX/OBJ 导出、资产库 pref 条目（`path`）可用；`asset.library_refresh` 在 headless poll 失败（context incorrect）→ 资产库交互刷新/浏览需 UI 上下文。
- **2 项 `UI_CONTEXT_REQUIRED`**：
  - Sculpt 雕刻/笔刷（第 8 项）：headless 可建 Multires 并进入 Sculpt、读取 Draw 笔刷，但 `bpy.ops.sculpt.brush_stroke` 在 headless poll 失败（`context is incorrect`，日志 `logs/08_sculpt_headless.log`）；GUI 窗口/VIEW_3D/WINDOW 上下文中同样调用返回 `FINISHED`（`logs/08_sculpt_ui.log`）→ 雕刻笔刷自动化必须在 GUI 会话中执行并由人看结果。
  - GUI 交互/脚本注入（第 20 项）：GUI 模式用 `--python` 注入脚本成功、`wm.window_new` 成功；`window.event_simulate` 未加 `--enable-event-simulate` 时失败（失败日志保留），加该开关后接受 MOUSEMOVE；`poselib.apply_pose_asset`/`asset.library_refresh` 在该 override 下仍 poll 失败；纯 headless 不能驱动 GUI 点击/事件。

## 2. MCP / GUI 的定位

- **MCP（候选辅助，不进入主流程/CI）**：`rust-blender-mcp 0.6.0` 在 Blender 5.3.1/macOS arm64 上 10/10 通过（含 headless 启动、结构化 scene/object/set/exec/render、loopback 127.0.0.1、断连重连、guarded 权限边界与卸载清理），且支持默认 unix pipe + 显式 `127.0.0.1` TCP + token；默认 guarded 能阻止 `open()`/`subprocess` 读写，但不是 OS 沙箱。适合作为**可选的、临时的、人工监督下的本地场景检查/交互辅助**；不用于无人值守批处理或不可信输入；用完停止并卸载，禁止 0.0.0.0/公网；验证后已卸载（`~/.warfire/env` 当前不存在）。
- **GUI**：Sculpt 笔刷、姿态库资产应用、Asset Library 浏览/刷新、人工视觉审核必须保留 GUI 上下文；不把这些操作写进 CI/无人值守流水线。
- **候选 A（ahujasid/mcp-for-blender 2.7.0，GPL-3.0-or-later）**：已评估未选用/未安装；其核心 `execute_code`、默认 localhost:9876 socket、telemetry/外部生成服务与 GUI 插件依赖带来更高权限/许可/合规审查成本；若未来确需，必须独立 venv+隔离 Blender config 安装固定 commit，关闭远程绑定/telemetry，按最小权限验证后再评估。

## 3. 对 P0/P1 美术生产的具体建议

1. **继续以 `tools/art_pipeline` 文本脚本为唯一可复现生产线**：模型/材质/骨骼/动画/渲染/图集/Validator/Manifest 全部 CLI+bpy；P0 当前已覆盖古埃及 Age I 样张（M1B-R3-D 最终证据 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`），不改产品/内容包/Schema/地图/ADR/UNSET/`art_assets/**`/`temperate_v1`。
2. **继续用外部 `/usr/bin/python3` + Pillow 生成带字体标签的预览/图集/对比板**：Blender 内置 numpy 可做像素图集/并排对比（第 19 项 `HEADLESS_FULL`），但文字标签/中文标注仍由 Pillow 子集完成；不要在 Blender 内重复实现排版。
3. **默认 Eevee 迭代，Cycles 按需质量渲染**：第 16 项实测 Eevee/Cycles 透明 RGBA 与批渲染均可用；性能基准沿用既有 M1B-R3 数据并继续在最终验收批次如实记录，不用小测试耗时冒充生产基准。
4. **重拓扑/体素（第 9 项）流程加人工门禁**：Voxel Remesh 后必须重建/验证 UV（原 UV 丢失已在矩阵确认），抽稀/QuadriFlow 的拓扑流、接缝、剪影需人工/Validator 检查；不要直接把 voxel 结果当生产 UV 资产。
5. **姿态库（第 11 项）**：脚本创建/命名/Action asset_mark/NLA 可批处理；需要从资产浏览器应用到骨架时走 GUI 或直接以脚本绑定对应 Action（数据等价路径），并把交互应用列为人工步骤。
6. **毛发/发束（第 13 项）**：如果 P1 角色需要成品发束，先补 Curve-to-Mesh/Geometry Nodes 管面转换与导出验证（当前仅边/点转换，不满足成品管面）；否则角色式样优先用既有低模/卡片/预渲染方案，不把 `hair_curves→Mesh` 直接接入资产。
7. **Asset Library（第 18 项）**：`.blend`/资产元数据/append/link/GLB/FBX/OBJ 可脚本化；资产浏览器刷新/人工挑选保留 GUI，不作为 headless 自动化前置条件。
8. **Sculpt（第 8 项）**：仅在 GUI 会话中使用自动化笔刷脚本做辅助雕刻/检查，输出需人工视觉审核；不要宣称无头全自动雕刻。
9. **MCP 可选用途**：本地临时会话中查看场景/验证截图/快速试改与读回（必须 `--exec off`/默认 guarded、仅 127.0.0.1、固定 v0.6.0、隔离 env、用完卸载）；生产提交物仍由 CLI 脚本 + Validator + EVIDENCE 产出。

## 4. 未完成 / 限制 / BACKLOG

- 能力矩阵未穷尽所有高级节点、复杂绑定/布料/毛发渲染质量或生产规模性能；这些属于后续资产批次验证范围，不把本次小规模能力探针当成生产验收。
- BLD-CAP-03（U-D5 已授权的 AI 多模态读图与本地 Image-to-3D 可行性）**未在本批执行**，状态仍 `PLANNED`；本批未安装任何 Image-to-3D 工具/权重、未上传素材。
- MCP 仅验证 `rust-blender-mcp 0.6.0`，且已卸载；候选 A 未安装/未实测兼容性；未来若复用需按固定版本/许可/哈希/隔离步骤重新安装并重跑 10 项。
- 本批不修改产品代码、内容包、Schema/协议/地图、A/B/C、P00–P15、ADR、UNSET、`art_assets/**`、`temperate_v1`；不提交二进制/依赖/插件/权重；不跑 `--full`；状态 **IN_REVIEW**。

## 5. BLD-CAP-03：AI 视觉闭环与本地 Image-to-3D 结论（IN_REVIEW）

- **AI 视觉反馈闭环**（[VISUAL_LOOP.md](VISUAL_LOOP.md)；证据 `~/.warfire/smoke/m1-blender-capability-20261222/visual_loop/`）：当前 Agent 真实多模态读图 5 张已提交 M1B-R3 渲染/预览（只读，未改 R3 证据）→ 按检查表输出缺陷 → 在 `tools/blender_capability/scripts/visual_loop_sandbox.py` 独立 CAP 沙盒中完成两轮修改（比例/宽领/金饰/材质噪声凹凸/三点光/队色/构图/棕榈叶形/软接触阴影）→ Blender 重渲染 → before/after 对比（`before_after_comparison.png`）。AI 视觉仅作**评审辅助**，**不替代项目负责人视觉验收**；沙盒不是正式资产，未写入 `art_pipeline`/`art_assets`/运行时；遗留遮挡、简化体块与 dither 阴影需后续人工复核。
- **本地开源 Image-to-3D**（[IMAGE_TO_3D_FEASIBILITY.md](IMAGE_TO_3D_FEASIBILITY.md)；证据 `~/.warfire/smoke/m1-blender-capability-20261222/image_to_3d/`）：评估 2 候选（TripoSR MIT；Shap-E MIT 仅元数据评估未安装），隔离安装实测 TripoSR（commit `107cefdc…`，仓库无 tag/release）：权重 1.6GiB SHA 校验通过，Apple M5 MPS + torchmcubes CPU 补丁后推理 1.208s / 总 6.089s，输出 14,002 顶点 / 27,880 三角面（无 UV、非水密、9 分量、顶点色、任意尺度），OBJ/GLB 可导入 Blender 5.3.1 并减面/自动权重测试；预览为粗糙块面，**仅供技术可行性/候选研究，不满足 P0 生产标准，不作正式资产**；验证后隔离 env/权重/依赖已清理（`~/.warfire/env` 不存在），未上传素材、未提交二进制/权重。**结论：Image-to-3D 仅候选可行性，不替代 P0 原创程序化管线/授权审查。**
