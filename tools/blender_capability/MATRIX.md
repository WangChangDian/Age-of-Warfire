# BLD-CAP-01：Blender 5.3.1 自动化能力矩阵（20 项，实际执行）

> 状态：**IN_REVIEW**（实际执行证据，不代表 P0 视觉验收通过、风格冻结或批量生产）
> 执行环境：macOS 27.2.1 arm64 / Apple M5 / 24 GB；Blender **5.3.1**（`/Applications/Blender.app/Contents/MacOS/Blender`，内置 Python 3.13.13）；隔离 `BLENDER_USER_CONFIG`/`BLENDER_USER_SCRIPTS`/`BLENDER_USER_EXTENSIONS` 均指向证据目录 `home/`，未改全局 Blender 配置。
> 证据目录：`~/.warfire/smoke/m1-blender-capability-20261222/`（`capability_matrix.json`、`logs/`、`matrix/`）；仓库快照：`tools/blender_capability/capability_matrix.json`。
> 重新执行：`/usr/bin/python3 tools/blender_capability/scripts/run_capability_matrix.py --evidence-dir "$HOME/.warfire/smoke/m1-blender-capability-20261222"`（实际 Blender 调用在本文逐项记录；失败日志均保留，未伪造成功）。

## 1. 汇总统计

| 归类 | 数量 | 项 |
|---|---:|---|
| `HEADLESS_FULL` | 14 | 1, 2, 3, 4, 5, 6, 7, 10, 12, 14, 15, 16, 17, 19 |
| `HEADLESS_PARTIAL` | 4 | 9, 11, 13, 18 |
| `UI_CONTEXT_REQUIRED` | 2 | 8, 20 |
| `EXTRA_PLUGIN_OR_TOOL_REQUIRED` | 0 | — |
| `UNVERIFIABLE` | 0 | — |
| **合计** | **20** | 每项恰好归入一类 |

分类口径：`HEADLESS_FULL`=全部核心步骤可无头脚本复现；`HEADLESS_PARTIAL`=核心可用但存在 UV 丢失/交互上下文/几何降级或需人工质量复核；`UI_CONTEXT_REQUIRED`=关键操作需 GUI 窗口/事件/资产浏览器上下文；`EXTRA_PLUGIN_OR_TOOL_REQUIRED`=需额外插件/工具；`UNVERIFIABLE`=无法验证。

## 2. 20 项总览

| # | 能力项 | 归类 | exit | 耗时(s) | 步骤通过 | 日志 | 限制摘要 |
|---|---|---|---:|---:|---:|---|---|
| 1 | Headless 启动与 bpy/Python API | `HEADLESS_FULL` | 0 | 0.79 | 4/4 | `logs/01_headless.log` | 无功能限制；Blender 不在全局 PATH，本矩阵一律用绝对路径调用；未改全局 Blender 配置（隔离 BLENDER_USER_*）。 |
| 2 | 基础网格/曲线创建与变换 | `HEADLESS_FULL` | 0 | 0.614 | 3/3 | `logs/02_mesh_curve.log` | 网格/曲线创建与变换均通过；曲线求值转网格为只读验证，不替代导出测试（见第 13 项）。 |
| 3 | BMesh 拓扑编辑（bevel/extrude 等） | `HEADLESS_FULL` | 0 | 0.615 | 3/3 | `logs/03_bmesh.log` | bmesh extrude/bevel 均通过并保存 .blend；复杂拓扑/UV 质量仍需人工检查。 |
| 4 | 修改器组合（Boolean/Solidify/Bevel/Subsurf/Decimate/Remesh Voxel） | `HEADLESS_FULL` | 0 | 0.75 | 7/7 | `logs/04_modifiers.log` | 六类修改器与组合栈均能求值；未做全部求解器边界情况与视觉质量验收。 |
| 5 | Geometry Nodes 创建与 bake | `HEADLESS_FULL` | 0 | 0.735 | 3/3 | `logs/05_geometry_nodes.log` | 基本 Geometry Nodes 组创建、求值与 modifier_apply 烘焙到网格均通过；复杂节点树/实例化/域处理未穷尽。 |
| 6 | 材质/Shader Node（Principled/程序化纹理/图像纹理/粗糙度凹凸） | `HEADLESS_FULL` | 0 | 3.794 | 3/3 | `logs/06_material.log` | Principled + Noise/ColorRamp/Image Texture/Bump/Roughness 连接与 Eevee 渲染通过；最终风格/着色质量仍需视觉验收。 |
| 7 | UV 展开/打包 | `HEADLESS_FULL` | 0 | 1.062 | 3/3 | `logs/07_uv.log` | smart_project + pack_islands 无头通过，UV 落在 0..1；接缝布局、texel density 与拉伸质量需人工/工具复核。 |
| 8 | Sculpt 雕刻/笔刷自动化（headless 与 UI 分别尝试） | `UI_CONTEXT_REQUIRED` | 0 | 0.702 | 4/5 | `logs/08_sculpt_headless.log`, `logs/08_sculpt_ui.log` | headless 能建 Multires 并进入 Sculpt 模式、读取 Draw 笔刷，但 bpy.ops.sculpt.brush_stroke 在 headless poll 失败（context incorrect，日志保留）；GUI 窗口/VIEW_3D/WINDOW 上下文中… |
| 9 | 重拓扑/减面/体素融合质量 | `HEADLESS_PARTIAL` | 0 | 0.687 | 4/4 | `logs/09_retopo.log` | Decimate(0.2)、Voxel Remesh(0.12)、QuadriFlow(400 faces) 均无头执行且非流形边=0；但 Voxel 后 UV 图层丢失（原 UV 不保留），生产级拓扑流向/剪影/UV 质量需人工复核，故 HEADLESS_PARTIAL。 |
| 10 | Armature/自动权重/蒙皮 | `HEADLESS_FULL` | 0 | 0.606 | 3/3 | `logs/10_rig_skin.log` | 两骨骼 Armature + ARMATURE_AUTO 自动权重 114/114 顶点加权，姿态旋转后最大顶点位移 0.346366；复杂多骨权重、扭曲修正与服装穿插仍需人工检查。 |
| 11 | Action/关键帧/姿态库/NLA | `HEADLESS_PARTIAL` | 0 | 0.611 | 4/5 | `logs/11_animation.log` | Action 关键帧、层化 F-curves（3 条，layers/slots）、asset_mark（姿态库资产元数据）与 NLA strip 均通过；legacy poselib.new 在此版本不可调用、poselib.apply_pose_asset 在 headless 与本次 … |
| 12 | 布料/物理/毛发/粒子模拟 | `HEADLESS_FULL` | 0 | 0.634 | 5/5 | `logs/12_simulation.log` | Cloth 缓存 bake 完成（局部 Z 变化 0.5365）、80 根 Hair 粒子系统及 hair dynamics bake FINISHED、Emitter 粒子 40（存活 26，第 8 帧）、Rigid Body 球体 15 帧后 z 2.0→0.3322；长时模拟/碰撞质… |
| 13 | 曲线/毛发曲线转网格及导出 | `HEADLESS_PARTIAL` | 0 | 0.692 | 6/6 | `logs/13_curves_export.log` | Bezier 带 bevel 曲线转网格（104 verts/96 polys）并成功导出 GLB/FBX/OBJ；bpy.data.hair_curves 创建并转 Mesh 仅得 edge/point 几何（50 verts/0 polys），对应 GLB 仅 184 字节，不是成品发… |
| 14 | 灯光/World/色彩管理 | `HEADLESS_FULL` | 0 | 1.359 | 4/4 | `logs/14_lighting_color.log` | World 渐变节点、Area/Sun/Point 三灯与 AgX + Medium High Contrast + sRGB + 渲染通过；未做色彩管理跨引擎一致性验收。 |
| 15 | 正交相机/投影标定 | `HEADLESS_FULL` | 0 | 0.73 | 2/2 | `logs/15_ortho_camera.log` | 标准 1280×720、Yaw45/Elev30、ortho_scale=14.142136 下 121 个网格点投影最大误差 0.000284 px（<0.05px），与项目 128×64 公式一致。 |
| 16 | Eevee/Cycles 渲染/降噪/透明/批渲染 | `HEADLESS_FULL` | 0 | 0.983 | 3/3 | `logs/16_render.log` | Eevee(96×96,4 samples) 0.179s 与 Cycles CPU(96×96,4 samples, denoise) 0.085s 均输出透明 RGBA（alpha 0..1），两帧批渲染成功；仅为能力验证，不代表生产分辨率/性能基准。 |
| 17 | 贴图烘焙（Normal/AO/Diffuse） | `HEADLESS_FULL` | 0 | 0.64 | 3/3 | `logs/17_bake.log` | Cycles CPU 4 samples 下 128×128 Normal/AO/Diffuse 烘焙均 FINISHED 并保存非空图像；仅简单立方体测试，高模到低模/ cage/UDIM 未验证。 |
| 18 | Asset append/link/Asset Library + GLB/FBX/OBJ 导出 | `HEADLESS_PARTIAL` | 0 | 0.706 | 8/9 | `logs/18_asset_library_export.log` | asset_mark 元数据、源 .blend 保存、append（本地副本）与 link（library 引用）均通过；临时资产库 pref 条目可创建（path 正确）；asset.library_refresh 在 headless poll 失败（context incorrect… |
| 19 | 图像后处理/图集/对比预览 | `HEADLESS_FULL` | 0 | 0.64 | 3/3 | `logs/19_image_postprocess.log` | Blender 内置 numpy 2.3.4 + bpy 图像像素读写完成 2×2 图集(128×128)与并排对比图(132×64)保存/回读校验；文字标签/带字体标注预览仍由项目外部 Pillow 完成。 |
| 20 | 需 GUI 交互/脚本注入能力（含 UI 侧操作尝试，失败日志保留） | `UI_CONTEXT_REQUIRED` | 0 | 4.865 | 3/6 | `logs/20_gui_inject_no_eventsim.log`, `logs/20_gui_inject_eventsim.log`, `logs/20_osascript_probe.log` | GUI 模式下用 --python 注入脚本成功（window/screen/VIEW_3D/WINDOW 均存在），wm.window_new FINISHED；window.event_simulate 未加 --enable-event-simulate 时失败（失败日志保留），加该… |

## 3. P0/P1 美术生产结论

- **主批处理继续使用 Blender CLI + bpy + Geometry Nodes / Shader Nodes + 现有 `tools/art_pipeline` 脚本**：20 项中 14 项 `HEADLESS_FULL`，已覆盖建模、BMesh、修改器、节点、材质、UV、绑定蒙皮、动画/NLA、布料/物理/毛发/粒子、渲染（Eevee/Cycles 透明/批渲染）、烘焙、标定、导出与图像后处理。
- `HEADLESS_PARTIAL`（4 项）在 P0/P1 自动化中可用但须配人工/补充步骤：9 重拓扑质量（Voxel 丢 UV、需视觉复核）、11 姿态库资产应用（需资产浏览器/UI；Action/NLA/asset_mark 已可用）、13 毛发曲线转成品管面（需额外 Curve-to-Mesh/Geometry Nodes；毛发 GLB 仅 184 bytes 边点几何）、18 Asset Library 刷新/浏览（append/link/export 已可用）。
- `UI_CONTEXT_REQUIRED`（2 项）：Sculpt 笔刷 `brush_stroke` 在 headless poll 失败、GUI 窗口/VIEW_3D 上下文成功；GUI 事件注入需 `--enable-event-simulate` 与窗口上下文，不能作为无头主流水线依赖。
- **无** `EXTRA_PLUGIN_OR_TOOL_REQUIRED` 或 `UNVERIFIABLE` 项（现有 Blender 5.3.1 自带能力足够覆盖当前 P0/P1 需求；MCP/GUI 仅作辅助，详见 `MCP_REVIEW.md` 与 `BLENDER_PIPELINE_RECOMMENDATION.md`）。

## 4. 逐项实际执行记录

### 01. Headless 启动与 bpy/Python API

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.79 s；**步骤**：4/4 passed。
- **日志**：`logs/01_headless.log`
- **证据**：`matrix/01_headless.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 1 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `bpy_import_and_version` | ✅ | `{"blender": "5.3.1", "python": "3.13.13", "binary": "/Applications/Blender.app/Contents/MacOS/Blender"}` |
  | `background_flag` | ✅ | `{"background": true}` |
  | `bpy_ops_and_depsgraph` | ✅ | `{"verts": 114, "edges": 240, "polys": 128}` |
  | `save_blend` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/01_headless.blend", "bytes": 90293}` |
- **限制**：无功能限制；Blender 不在全局 PATH，本矩阵一律用绝对路径调用；未改全局 Blender 配置（隔离 BLENDER_USER_*）。

### 02. 基础网格/曲线创建与变换

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.614 s；**步骤**：3/3 passed。
- **日志**：`logs/02_mesh_curve.log`
- **证据**：`matrix/02_mesh_curve.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 2 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `mesh_primitive_and_transform` | ✅ | `{"location": [1.0, 2.0, 0.5], "scale": [1.2, 0.8, 1.5], "counts": {"verts": 8, "edges": 12, "polys": 6}}` |
  | `curve_create_and_evaluate` | ✅ | `{"curve_points": 3, "bevel_depth": 0.05999999865889549, "mesh_verts": 200, "mesh_polys": 192}` |
  | `save_blend` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/02_mesh_curve.blend"}` |
- **限制**：网格/曲线创建与变换均通过；曲线求值转网格为只读验证，不替代导出测试（见第 13 项）。

### 03. BMesh 拓扑编辑（bevel/extrude 等）

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.615 s；**步骤**：3/3 passed。
- **日志**：`logs/03_bmesh.log`
- **证据**：`matrix/03_bmesh.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 3 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `bmesh_extrude_face_region` | ✅ | `{"verts": 12, "faces": 11, "edges": 20}` |
  | `bmesh_bevel_edges` | ✅ | `{"before_edges": 20, "verts": 68, "faces": 67, "edges": 132}` |
  | `bmesh_to_mesh_object` | ✅ | `{"verts": 68, "polys": 67, "volume": 1.6629}` |
- **限制**：bmesh extrude/bevel 均通过并保存 .blend；复杂拓扑/UV 质量仍需人工检查。

### 04. 修改器组合（Boolean/Solidify/Bevel/Subsurf/Decimate/Remesh Voxel）

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.75 s；**步骤**：7/7 passed。
- **日志**：`logs/04_modifiers.log`
- **证据**：`matrix/04_modifiers.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 4 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `boolean_difference_eval` | ✅ | `{"verts": 14, "edges": 21, "polys": 9}` |
  | `solidify_modifier_eval` | ✅ | `{"before": {"verts": 8, "edges": 12, "polys": 6}, "after": {"verts": 16, "edges": 24, "polys": 12}}` |
  | `bevel_modifier_eval` | ✅ | `{"before": {"verts": 8, "edges": 12, "polys": 6}, "after": {"verts": 56, "edges": 108, "polys": 54}}` |
  | `subsurf_modifier_eval` | ✅ | `{"before": {"verts": 8, "edges": 12, "polys": 6}, "after": {"verts": 98, "edges": 192, "polys": 96}}` |
  | `decimate_modifier_eval` | ✅ | `{"before": {"verts": 8, "edges": 12, "polys": 6}, "after": {"verts": 5, "edges": 9, "polys": 6}}` |
  | `remesh_modifier_eval` | ✅ | `{"before": {"verts": 8, "edges": 12, "polys": 6}, "after": {"verts": 152, "edges": 300, "polys": 150}}` |
  | `combined_modifier_stack_eval` | ✅ | `{"verts": 138, "edges": 298, "polys": 164}` |
- **限制**：六类修改器与组合栈均能求值；未做全部求解器边界情况与视觉质量验收。

### 05. Geometry Nodes 创建与 bake

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.735 s；**步骤**：3/3 passed。
- **日志**：`logs/05_geometry_nodes.log`
- **证据**：`matrix/05_geometry_nodes.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 5 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `geometry_nodes_group_created` | ✅ | `{"nodes": ["NodeGroupInput", "NodeGroupOutput", "GeometryNodeMeshCube", "GeometryNodeTransform"], "links": 3}` |
  | `geometry_nodes_evaluated` | ✅ | `{"verts": 8, "edges": 12, "polys": 6}` |
  | `geometry_nodes_baked_to_mesh` | ✅ | `{"operator": ["FINISHED"], "verts": 8, "polys": 6, "modifiers_left": 0}` |
- **限制**：基本 Geometry Nodes 组创建、求值与 modifier_apply 烘焙到网格均通过；复杂节点树/实例化/域处理未穷尽。

### 06. 材质/Shader Node（Principled/程序化纹理/图像纹理/粗糙度凹凸）

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：3.794 s；**步骤**：3/3 passed。
- **日志**：`logs/06_material.log`
- **证据**：`matrix/06_material.blend`, `matrix/06_material_render.png`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 6 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `principled_and_texture_nodes` | ✅ | `{"nodes": ["ShaderNodeBsdfPrincipled", "ShaderNodeOutputMaterial", "ShaderNodeTexNoise", "ShaderNodeValToRGB", "ShaderNodeTexImage", "ShaderNodeBump"], "links": 6, "bsdf_inputs": ["Base Color", "Metallic", "Roughness", "IOR", "Alpha", "Thin Wall", "Normal", "Weight", "Diffuse Roughness", "Subsurface Weight", "Subsurfac…` |
  | `procedural_noise_bump_roughness` | ✅ | `{"noise_scale": 9.0, "bump_strength": 0.3499999940395355}` |
  | `material_render_eevee` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/06_material_render.png", "bytes": 9877}` |
- **限制**：Principled + Noise/ColorRamp/Image Texture/Bump/Roughness 连接与 Eevee 渲染通过；最终风格/着色质量仍需视觉验收。

### 07. UV 展开/打包

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：1.062 s；**步骤**：3/3 passed。
- **日志**：`logs/07_uv.log`
- **证据**：`matrix/07_uv.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 7 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `uv_smart_project` | ✅ | `{"operator": ["FINISHED"], "uv_layers": ["UVMap"]}` |
  | `uv_pack_islands` | ✅ | `{"operator": ["FINISHED"], "bounds": {"u_min": 0.001973, "u_max": 0.998027, "v_min": 0.001973, "v_max": 0.703363}}` |
  | `uv_bounds_within_unit_square` | ✅ | `{"u_min": 0.001973, "u_max": 0.998027, "v_min": 0.001973, "v_max": 0.703363}` |
- **限制**：smart_project + pack_islands 无头通过，UV 落在 0..1；接缝布局、texel density 与拉伸质量需人工/工具复核。

### 08. Sculpt 雕刻/笔刷自动化（headless 与 UI 分别尝试）

- **归类**：`UI_CONTEXT_REQUIRED`；**退出码**：`0`；**总耗时（wall）**：0.702 s；**步骤**：4/5 passed。
- **日志**：`logs/08_sculpt_headless.log`, `logs/08_sculpt_ui.log`
- **证据**：`matrix/08_sculpt_headless.blend`, `matrix/08_sculpt_ui.blend`, `matrix/ui_sculpt_result.json`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 8 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --factory-startup  --python tools/blender_capability/scripts/capability_ui_probe.py -- sculpt /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/ui_sculpt_result.json /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `multires_subdivide` | ✅ | `{"modifier": "MultiRes", "levels": 1}` |
  | `enter_sculpt_mode_headless` | ✅ | `{"mode": "SCULPT", "brush": "Draw"}` |
  | `sculpt_brush_stroke_headless` | ❌ | `{"error": "RuntimeError('Operator bpy.ops.sculpt.brush_stroke.poll() failed, context is incorrect')", "exception_type": "RuntimeError"}` |
  | `gui_multires_and_sculpt_mode` | ✅ | `{"subdivide": ["FINISHED"], "mode_set": ["FINISHED"], "mode": "SCULPT", "brush": "Draw"}` |
  | `gui_sculpt_brush_stroke` | ✅ | `{"operator": ["FINISHED"]}` |
- **限制**：headless 能建 Multires 并进入 Sculpt 模式、读取 Draw 笔刷，但 bpy.ops.sculpt.brush_stroke 在 headless poll 失败（context incorrect，日志保留）；GUI 窗口/VIEW_3D/WINDOW 上下文中的同一笔刷调用返回 FINISHED。因此笔刷自动化归为 UI_CONTEXT_REQUIRED，不能作为纯 headless 能力。

### 09. 重拓扑/减面/体素融合质量

- **归类**：`HEADLESS_PARTIAL`；**退出码**：`0`；**总耗时（wall）**：0.687 s；**步骤**：4/4 passed。
- **日志**：`logs/09_retopo.log`
- **证据**：`matrix/09_retopo.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 9 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `base_highres_mesh` | ✅ | `{"verts": 482, "edges": 992, "polys": 512}` |
  | `decimate_ratio_0.2` | ✅ | `{"verts": 98, "edges": 271, "faces": 175, "non_manifold_edges": 0, "boundary_edges": 0, "volume": 4.038261}` |
  | `voxel_remesh_0.12` | ✅ | `{"verts": 1328, "edges": 2652, "faces": 1326, "non_manifold_edges": 0, "boundary_edges": 0, "volume": 4.056081, "uv_layers": []}` |
  | `quadriflow_remesh_headless` | ✅ | `{"operator": ["FINISHED"], "verts": 392, "edges": 780, "faces": 390, "non_manifold_edges": 0, "boundary_edges": 0, "volume": 4.058906}` |
- **限制**：Decimate(0.2)、Voxel Remesh(0.12)、QuadriFlow(400 faces) 均无头执行且非流形边=0；但 Voxel 后 UV 图层丢失（原 UV 不保留），生产级拓扑流向/剪影/UV 质量需人工复核，故 HEADLESS_PARTIAL。

### 10. Armature/自动权重/蒙皮

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.606 s；**步骤**：3/3 passed。
- **日志**：`logs/10_rig_skin.log`
- **证据**：`matrix/10_rig_skin.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 10 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `armature_created` | ✅ | `{"bones": ["root", "spine"]}` |
  | `parent_armature_auto_weights` | ✅ | `{"operator": ["FINISHED"], "vertex_groups": ["root", "spine"], "weighted_verts": 114, "total_verts": 114}` |
  | `pose_deformation_evaluated` | ✅ | `{"max_vertex_delta": 0.346366}` |
- **限制**：两骨骼 Armature + ARMATURE_AUTO 自动权重 114/114 顶点加权，姿态旋转后最大顶点位移 0.346366；复杂多骨权重、扭曲修正与服装穿插仍需人工检查。

### 11. Action/关键帧/姿态库/NLA

- **归类**：`HEADLESS_PARTIAL`；**退出码**：`0`；**总耗时（wall）**：0.611 s；**步骤**：4/5 passed。
- **日志**：`logs/11_animation.log`
- **证据**：`matrix/11_animation.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 11 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `action_keyframes_created` | ✅ | `{"action": "AnimArmatureAction", "frame_range": [1.0, 20.0]}` |
  | `action_layered_fcurves_readable` | ✅ | `{"fcurves": 3, "paths": ["pose.bones[\"bone\"].rotation_euler", "pose.bones[\"bone\"].rotation_euler", "pose.bones[\"bone\"].rotation_euler"], "layers": [{"layer": "Layer", "strip_type": "KEYFRAME", "channelbags": 1}], "is_action_layered": true, "slots": ["OBAnimArmature"]}` |
  | `action_asset_mark_for_pose_library` | ✅ | `{"asset_mark": true}` |
  | `nla_strip_push_and_evaluate` | ✅ | `{"track": "CapNLATrack", "strip": "CapStrip", "frame_start": 1.0, "frame_end": 20.0}` |
  | `poselib_apply_pose_asset_headless` | ❌ | `{"error": "RuntimeError('Error: No asset in context\\n')", "note": "modern pose-library apply uses the asset browser/UI context; Action asset_mark + manual action assignment work headlessly"}` |
- **限制**：Action 关键帧、层化 F-curves（3 条，layers/slots）、asset_mark（姿态库资产元数据）与 NLA strip 均通过；legacy poselib.new 在此版本不可调用、poselib.apply_pose_asset 在 headless 与本次 GUI override 均因无 asset 上下文失败，交互式姿态库浏览器应用需 UI 上下文，故 HEADLESS_PARTIAL。

### 12. 布料/物理/毛发/粒子模拟

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.634 s；**步骤**：5/5 passed。
- **日志**：`logs/12_simulation.log`
- **证据**：`matrix/12_simulation.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 12 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `cloth_simulation_bake` | ✅ | `{"bake_ok": true, "bake_error": null, "max_z_start": 0.0, "max_z_end": -0.5365, "delta": 0.5365}` |
  | `hair_particle_system_created` | ✅ | `{"type": "HAIR", "count": 80, "hair_length": 0.6000000238418579}` |
  | `hair_dynamics_bake` | ✅ | `{"operator": ["FINISHED"], "particles": 80, "use_hair_dynamics": true}` |
  | `particle_emitter_simulation_evaluated` | ✅ | `{"particle_count": 40, "alive": 26, "type": "EMITTER"}` |
  | `rigid_body_physics_evaluated` | ✅ | `{"z_after_15_frames": 0.3322}` |
- **限制**：Cloth 缓存 bake 完成（局部 Z 变化 0.5365）、80 根 Hair 粒子系统及 hair dynamics bake FINISHED、Emitter 粒子 40（存活 26，第 8 帧）、Rigid Body 球体 15 帧后 z 2.0→0.3322；长时模拟/碰撞质量未做性能验收。

### 13. 曲线/毛发曲线转网格及导出

- **归类**：`HEADLESS_PARTIAL`；**退出码**：`0`；**总耗时（wall）**：0.692 s；**步骤**：6/6 passed。
- **日志**：`logs/13_curves_export.log`
- **证据**：`matrix/13_curves_export.blend`, `matrix/13_export.glb`, `matrix/13_export.fbx`, `matrix/13_export.obj`, `matrix/13_hair_export.glb`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 13 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `bezier_curve_to_mesh` | ✅ | `{"operator": ["FINISHED"], "type": "MESH", "verts": 104, "polys": 96}` |
  | `hair_curves_create_and_convert_to_mesh` | ✅ | `{"operator": ["FINISHED"], "type": "MESH", "verts": 50, "polys": 0}` |
  | `export_hair_curve_mesh_glb` | ✅ | `{"operator": ["FINISHED"], "bytes": 184, "note": "hair curve mesh is edge/point geometry (0 polygons)"}` |
  | `export_glb` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/13_export.glb", "bytes": 5912}` |
  | `export_fbx` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/13_export.fbx", "bytes": 15532}` |
  | `export_obj` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/13_export.obj", "bytes": 9192}` |
- **限制**：Bezier 带 bevel 曲线转网格（104 verts/96 polys）并成功导出 GLB/FBX/OBJ；bpy.data.hair_curves 创建并转 Mesh 仅得 edge/point 几何（50 verts/0 polys），对应 GLB 仅 184 字节，不是成品发束管面；生产发束需额外 Curve-to-Mesh/Geometry Nodes 处理，故 HEADLESS_PARTIAL。

### 14. 灯光/World/色彩管理

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：1.359 s；**步骤**：4/4 passed。
- **日志**：`logs/14_lighting_color.log`
- **证据**：`matrix/14_lighting_color.blend`, `matrix/14_lighting_color.png`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 14 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `world_nodes_gradient_background` | ✅ | `{"world_nodes": ["ShaderNodeBackground", "ShaderNodeOutputWorld", "ShaderNodeTexGradient"]}` |
  | `multiple_light_types_created` | ✅ | `{"lights": [{"type": "AREA", "energy": 500.0}, {"type": "SUN", "energy": 3.0}, {"type": "POINT", "energy": 200.0}]}` |
  | `color_management_agx_look_display` | ✅ | `{"view_transform": "AgX", "look": "AgX - Medium High Contrast", "look_requested_accepted": "AgX - Medium High Contrast", "display_device": "sRGB"}` |
  | `lighting_color_render` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/14_lighting_color.png", "bytes": 5103}` |
- **限制**：World 渐变节点、Area/Sun/Point 三灯与 AgX + Medium High Contrast + sRGB + 渲染通过；未做色彩管理跨引擎一致性验收。

### 15. 正交相机/投影标定

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.73 s；**步骤**：2/2 passed。
- **日志**：`logs/15_ortho_camera.log`
- **证据**：`matrix/15_ortho_camera.blend`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 15 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `ortho_camera_created` | ✅ | `{"ortho_scale": 14.142135620117188, "px_per_world_unit": 90.509668, "yaw_deg": 45.0, "elevation_deg": 30.0}` |
  | `projection_grid_calibration` | ✅ | `{"samples": 121, "max_error_px": 0.000284165}` |
- **限制**：标准 1280×720、Yaw45/Elev30、ortho_scale=14.142136 下 121 个网格点投影最大误差 0.000284 px（<0.05px），与项目 128×64 公式一致。

### 16. Eevee/Cycles 渲染/降噪/透明/批渲染

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.983 s；**步骤**：3/3 passed。
- **日志**：`logs/16_render.log`
- **证据**：`matrix/16_render.blend`, `matrix/16_render_blender_eevee.png`, `matrix/16_render_cycles.png`, `matrix/16_batch_01.png`, `matrix/16_batch_02.png`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 16 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `render_blender_eevee_rgba_transparent` | ✅ | `{"operator": ["FINISHED"], "elapsed_s": 0.178, "bytes": 5583, "alpha_min": 0.0, "alpha_max": 1.0, "transparent_ok": true, "denoise_ok": true, "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/16_render_blender_eevee.png"}` |
  | `render_cycles_rgba_transparent` | ✅ | `{"operator": ["FINISHED"], "elapsed_s": 0.054, "bytes": 5547, "alpha_min": 0.0, "alpha_max": 1.0, "transparent_ok": true, "denoise_ok": true, "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/16_render_cycles.png"}` |
  | `batch_two_frame_render` | ✅ | `{"frames": [{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/16_batch_01.png", "bytes": 3073}, {"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/16_batch_02.png", "bytes": 3102}]}` |
- **限制**：Eevee(96×96,4 samples) 0.179s 与 Cycles CPU(96×96,4 samples, denoise) 0.085s 均输出透明 RGBA（alpha 0..1），两帧批渲染成功；仅为能力验证，不代表生产分辨率/性能基准。

### 17. 贴图烘焙（Normal/AO/Diffuse）

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.64 s；**步骤**：3/3 passed。
- **日志**：`logs/17_bake.log`
- **证据**：`matrix/17_bake.blend`, `matrix/17_bake_normal.png`, `matrix/17_bake_ao.png`, `matrix/17_bake_diffuse.png`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 17 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `bake_normal` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/17_bake_normal.png", "bytes": 1071, "mean": 0.668, "range": 0.498}` |
  | `bake_ao` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/17_bake_ao.png", "bytes": 1345, "mean": 0.703, "range": 1.0}` |
  | `bake_diffuse` | ✅ | `{"operator": ["FINISHED"], "file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/17_bake_diffuse.png", "bytes": 1327, "mean": 0.4393, "range": 0.8431}` |
- **限制**：Cycles CPU 4 samples 下 128×128 Normal/AO/Diffuse 烘焙均 FINISHED 并保存非空图像；仅简单立方体测试，高模到低模/ cage/UDIM 未验证。

### 18. Asset append/link/Asset Library + GLB/FBX/OBJ 导出

- **归类**：`HEADLESS_PARTIAL`；**退出码**：`0`；**总耗时（wall）**：0.706 s；**步骤**：8/9 passed。
- **日志**：`logs/18_asset_library_export.log`
- **证据**：`matrix/18_asset_source.blend`, `matrix/18_export.glb`, `matrix/18_export.fbx`, `matrix/18_export.obj`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 18 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `asset_mark_metadata` | ✅ | `{"asset_data": true, "description": "BLD-CAP asset mark test"}` |
  | `asset_source_blend_saved` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/18_asset_source.blend"}` |
  | `asset_library_pref_entry` | ✅ | `{"name": "CapProbeLibrary", "path": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/asset_library", "existing_before": ["User Library"]}` |
  | `asset_library_refresh_headless` | ❌ | `{"error": "RuntimeError('Operator bpy.ops.asset.library_refresh.poll() failed, context is incorrect')"}` |
  | `append_object_from_blend` | ✅ | `{"object": "AssetCube", "library": null}` |
  | `link_object_from_blend` | ✅ | `{"object": "AssetCube", "library": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/18_asset_source.blend"}` |
  | `export_glb` | ✅ | `{"operator": ["FINISHED"], "bytes": 1748}` |
  | `export_fbx` | ✅ | `{"operator": ["FINISHED"], "bytes": 11820}` |
  | `export_obj` | ✅ | `{"operator": ["FINISHED"], "bytes": 930}` |
- **限制**：asset_mark 元数据、源 .blend 保存、append（本地副本）与 link（library 引用）均通过；临时资产库 pref 条目可创建（path 正确）；asset.library_refresh 在 headless poll 失败（context incorrect），Asset Library 交互浏览/刷新依赖 UI；GLB/FBX/OBJ 导出均通过，故 HEADLESS_PARTIAL。

### 19. 图像后处理/图集/对比预览

- **归类**：`HEADLESS_FULL`；**退出码**：`0`；**总耗时（wall）**：0.64 s；**步骤**：3/3 passed。
- **日志**：`logs/19_image_postprocess.log`
- **证据**：`matrix/19_tile_0.png`, `matrix/19_tile_1.png`, `matrix/19_tile_2.png`, `matrix/19_tile_3.png`, `matrix/19_atlas_2x2.png`, `matrix/19_comparison.png`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender_capability/scripts/capability_probe.py -- 19 /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `numpy_available_in_blender` | ✅ | `{"numpy": "2.3.4"}` |
  | `image_pixel_postprocess_atlas` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/19_atlas_2x2.png", "bytes": 1431, "size": [128, 128], "rgb_std": 0.2364}` |
  | `comparison_preview_side_by_side` | ✅ | `{"file": "/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/19_comparison.png", "bytes": 1060, "size": [132, 64]}` |
- **限制**：Blender 内置 numpy 2.3.4 + bpy 图像像素读写完成 2×2 图集(128×128)与并排对比图(132×64)保存/回读校验；文字标签/带字体标注预览仍由项目外部 Pillow 完成。

### 20. 需 GUI 交互/脚本注入能力（含 UI 侧操作尝试，失败日志保留）

- **归类**：`UI_CONTEXT_REQUIRED`；**退出码**：`0`；**总耗时（wall）**：4.865 s；**步骤**：3/6 passed。
- **日志**：`logs/20_gui_inject_no_eventsim.log`, `logs/20_gui_inject_eventsim.log`, `logs/20_osascript_probe.log`
- **证据**：`matrix/ui_gui_inject_result.json`, `matrix/ui_gui_inject_eventsim_result.json`
- **命令**：
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --factory-startup  --python tools/blender_capability/scripts/capability_ui_probe.py -- gui_inject /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/ui_gui_inject_result.json /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
  ```bash
  BLENDER_USER_CONFIG=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_config BLENDER_USER_SCRIPTS=/Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/home/blender_scripts /Applications/Blender.app/Contents/MacOS/Blender --factory-startup --enable-event-simulate --python tools/blender_capability/scripts/capability_ui_probe.py -- gui_inject /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222/matrix/ui_gui_inject_eventsim_result.json /Users/wangchangdian/.warfire/smoke/m1-blender-capability-20261222
  ```
  ```bash
  osascript System Events read-only probe (see logs/20_osascript_probe.log)
  ```
- **实测步骤**：
  | 步骤 | 通过 | 关键实测 |
  |---|---|---|
  | `gui_event_simulation_api` (without_enable_event_simulate) | ❌ | `{"error": "RuntimeError(\"Error: Not running with '--enable-event-simulate' enabled\\n\")"}` |
  | `gui_script_injection_via_cli_python` (with_enable_event_simulate) | ✅ | `{"note": "this probe itself was injected with Blender --factory-startup --python in GUI mode", "has_window": true, "has_screen": true, "has_area": true, "area_type": "VIEW_3D", "has_region": true, "region_type": "WINDOW", "area_types": ["PROPERTIES", "OUTLINER", "DOPESHEET_EDITOR", "VIEW_3D"], "window_event_simulate_av…` |
  | `gui_event_simulation_api` (with_enable_event_simulate) | ✅ | `{"note": "event_simulate(MOUSEMOVE) accepted"}` |
  | `gui_context_operator_window_new` (with_enable_event_simulate) | ✅ | `{"operator": ["FINISHED"], "window_count": 2}` |
  | `gui_poselib_apply_pose_asset_attempt` (with_enable_event_simulate) | ❌ | `{"error": "RuntimeError('Operator bpy.ops.poselib.apply_pose_asset.poll() failed, context is incorrect')"}` |
  | `gui_asset_library_refresh` (with_enable_event_simulate) | ❌ | `{"error": "RuntimeError('Operator bpy.ops.asset.library_refresh.poll() failed, context is incorrect')"}` |
- **限制**：GUI 模式下用 --python 注入脚本成功（window/screen/VIEW_3D/WINDOW 均存在），wm.window_new FINISHED；window.event_simulate 未加 --enable-event-simulate 时失败（失败日志保留），加该启动开关后接受 MOUSEMOVE；poselib.apply_pose_asset/asset.library_refresh 在本次简单 override 仍 poll 失败；osascript System Events 基础调用 exit 0（仅只读查询日志记录；未对项目文件/界面做写入）。纯 headless 不能驱动 GUI 点击/事件，归为 UI_CONTEXT_REQUIRED。

## 5. 失败/部分项原始日志说明

- 第 8 项 headless 失败：`logs/08_sculpt_headless.log`（`bpy.ops.sculpt.brush_stroke.poll() failed, context is incorrect`）；UI 成功：`logs/08_sculpt_ui.log`（`GUI ... brush_stroke FINISHED`）。
- 第 11 项：`logs/11_animation.log`（Action 层化 f-curves/asset_mark/NLA 通过；`poselib.apply_pose_asset` 报 `No asset in context`）。
- 第 18 项：`logs/18_asset_library_export.log`（Asset Library pref/path 通过；`asset.library_refresh.poll()` context incorrect）。
- 第 20 项失败保留：`logs/20_gui_inject_no_eventsim.log`（未加 `--enable-event-simulate` 时 `event_simulate` 失败）；通过：`logs/20_gui_inject_eventsim.log`；AppleScript 只读探针：`logs/20_osascript_probe.log`。
- 所有探针真实退出码均为 0（Blender 成功执行探针并输出机器可读结果），内部失败步骤以 `passed=false` 记录，未把失败改写为成功；未修改任何产品、内容包、ADR、A/B/C、UNSET、`art_assets/**`、`temperate_v1`，未安装全局软件/改全局 Blender 配置，未提交二进制。
