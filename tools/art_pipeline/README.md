# Warfire 2.5D Art Pipeline（M1B P0 古埃及技术原型骨架）

> 状态：**P0 PROVISIONAL 技术验证骨架**。本目录只包含可复现的文本脚本、配置、资产任务书与隔离 Godot 原型模板；不是正式内容包，不接入 `game/godot` 启动/战斗流程，不替换 `temperate_v1`，不授权批量生产。

## 1. 范围与原创边界

- 正式美术路线来自 ADR-0019：Orthographic 相机、世界 Yaw 45°、Elevation 30°、2:1 菱形网格、128×64 基准地砖、8 方向、局部 Team Color Mask、透明 RGBA。
- 本轮 P0 样张全部由项目原创 Blender Python 程序化几何/材质生成；未使用外部模型、照片、第三方贴图、AI 概念图或 AI 精灵帧。
- 相机/灯光、Blender 渲染、Alpha 清理、图集打包、Manifest 草案与 Validator 都已脚本化；原始 `.blend`、无损帧、Atlas 与截图只保存到本机 `~/.warfire/smoke/m1-p0-egypt-art-20261221/`，不提交普通 Git。

## 2. 目录结构

```text
tools/art_pipeline/
├── README.md
├── config/p0_egypt_age1.json                 # 相机/方向/画布/验收阈值配置
├── p0_specs/*/asset_spec.md                  # 8 份 P15 格式 P0 文本任务书
├── blender_batch_render/
│   ├── camera_rig.py                         # 标准正交相机、灯光、色彩管理与渲染配置
│   ├── mesh_helpers.py                       # 材质/基础网格/骨骼分组/软阴影辅助
│   ├── character_egypt.py                    # 古埃及 Age I 村民低模与 16 骨骼 Idle/Walk
│   ├── assets_egypt.py                       # 城镇中心、棕榈、灌木、岩石、浆果、金矿、地表
│   └── render_p0.py                          # 标定/单资产/单动作/单方向/批量/基准入口
├── atlas_builder/build_atlases.py            # Alpha RGB 外扩、高低图集、地形条带、预览图
├── asset_validator/validate_assets.py        # 文件/帧/方向/Alpha/锚点/Mask/哈希/标定检查
├── godot_prototype/
│   ├── project.godot / main.tscn / main.gd   # 隔离 Godot 4.8 原型场景（动态构建，无产品接入）
│   └── team_tint.gdshader                    # 局部 Team Color Mask shader
├── run_godot_prototype.sh                    # 复制模板+运行时资产、导入并抓取真实运行截图
└── test_art_pipeline.py                      # 只读静态自测（配置/任务书/脚本/大文件守卫）
```

## 3. 本机依赖与固定路径

在项目负责人当前工作站上实际使用：

- Blender：`/Applications/Blender.app/Contents/MacOS/Blender`，**Blender 5.3.1 arm64**（不在 `PATH` 中，脚本使用绝对路径）。
- Godot：`/Applications/Godot.app/Contents/MacOS/Godot`，**Godot 4.8.stable.official.6b1d9928d**。
- Python：`/usr/bin/python3`（系统 Python 3.9.6，含 Pillow 11.3.0、NumPy，用于图集打包、预览与 Validator）。
- Blender 内置 Python（3.13.13）只运行 `blender_batch_render/` 下脚本，不依赖系统 Pillow。

## 4. 坐标与相机契约

统一映射：Blender 世界坐标 `x = grid_j`、`y = grid_i`；标准正交相机位于 `( +X, +Y, +Z )` 方向、Yaw 45°、Elevation 30°、`sensor_fit=HORIZONTAL`，`ortho_scale = width / (64 * sqrt(2))`，得到约 **90.509668 px/世界单位**，使 1×1 世界单位水平面投影为 **128×64 px** 菱形。

```text
screen_x = origin_x + (i - j) * 64
screen_y = origin_y + (i + j) * 32      # Godot 屏幕 y 向下
```

- 已与产品 `game/godot/scripts/presentation/map_projection.gd` 的 `WarfireMapProjection` 对照，但**未修改**该产品脚本。
- Godot 原型使用 `TileMapLayer(TILE_SHAPE_ISOMETRIC, TILE_LAYOUT_DIAMOND_DOWN, tile_size=128×64)`，运行时断言 `layer.position + layer.map_to_local(cell)` 与 `WarfireMapProjection.cell_to_local(cell)` 最大误差 `0.000000000 px`，cell 往返误差 `0.0`。
- 灯光模板：画面左上暖主光、右侧冷补光、柔和背光；AgX / Medium High Contrast；透明 RGBA PNG；阴影分离。
- 角色与建筑的脚底/接触锚点写入相机配置与 Manifest；校验阈值 `0.05 px`，Blender 实测最大误差 `<0.0003 px`。

## 5. 可复现命令

以下实际输出目录仅是示例，可按日期命名，不提交 Git：

```bash
OUT="$HOME/.warfire/smoke/m1-p0-egypt-art-20261221"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
GODOT="/Applications/Godot.app/Contents/MacOS/Godot"

# 0) 仓内静态自测（不调用 Blender/Godot，检查配置、任务书、语法与无大文件误入）
/usr/bin/python3 tools/art_pipeline/test_art_pipeline.py

# 1) 相机、2:1 网格、锚点、2x2 footprint 与 1 单位高度标定（1280x720）
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode calibrate --output "$OUT" --samples 24 2>&1 | tee "$OUT/logs/calibration.log"

# 2) P0 样张批量渲染；也支持单个资产/动作/方向重渲染，例如：
#    --mode assets --asset villager --action idle --direction NE
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode assets --output "$OUT" --samples 20 2>&1 | tee "$OUT/logs/assets.log"

# 3) 可选清理资源对照视图重渲染（单资产批入口）
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode assets --asset terrain --output "$OUT" --samples 20

# 4) 代表性 1280x720 场景 Eevee/Cycles 稳定耗时基准（排除 warm-up）
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode benchmark --output "$OUT" --samples 32 2>&1 | tee "$OUT/logs/benchmark.log"

# 5) Alpha 清理、复制运行时资源、打包高/低图集、地形条带与预览图
/usr/bin/python3 tools/art_pipeline/atlas_builder/build_atlases.py \
  --render-dir "$OUT" 2>&1 | tee "$OUT/logs/atlas_build.log"

# 6) 隔离 Godot 4.8 项目：--headless --import + 真实窗口运行并抓取 7 张截图
./tools/art_pipeline/run_godot_prototype.sh "$OUT" 2>&1 | tee "$OUT/logs/godot_prototype_run.log"

# 7) 机器可读验收（含 7 张 Godot 截图与运行时日志门禁）
/usr/bin/python3 tools/art_pipeline/asset_validator/validate_assets.py \
  --render-dir "$OUT" --require-godot-evidence 2>&1 | tee "$OUT/logs/validator.log"
```

`run_godot_prototype.sh` 只把 `tools/art_pipeline/godot_prototype/` 模板、清理后的 runtime PNG、`runtime_manifest.json` 与产品 `map_projection.gd` 的只读副本复制到 smoke 下独立项目；不修改产品工程。运行截图必须在真实 Godot 4.8 运行中通过 `get_viewport().get_texture().get_image()` 捕获，不是 Blender 拼图。

## 6. 输出与 Manifest 结构

典型证据树：

```text
~/.warfire/smoke/m1-p0-egypt-art-20261221/
├── sources/*.blend                           # 可编辑 Blender 源（本机，不入 Git）
├── raw/                                      # 原始透明 RGBA 帧/静态样张
├── runtime/                                  # Alpha RGB 外扩后的运行时副本
│   ├── atlases/villager_{idle,walk}_{high,low}.png
│   ├── atlases/villager_{idle,walk}_mask_{high,low}.png
│   ├── atlases/terrain_atlas.png             # 10 x 128x64 横向条带
│   ├── units/egypt/age_01/villager/...       # 单帧 + local mask
│   ├── buildings/... / environment/... / terrain/...
├── previews/asset_contact_sheet.png          # 直接目检汇总
├── previews/villager_{idle,walk}_8dirs.png
├── previews/terrain_tile_samples.png
├── screenshots/01..06_*.png                  # 真实 Godot 4.8 运行截图
├── camera_calibration.json
├── benchmark.json
├── manifest_draft.json
├── runtime_manifest.json
├── validator_report.json
├── godot_prototype.log
└── EVIDENCE.md                               # 本机证据总说明
```

- `manifest_draft.json`：原始渲染入口、方向/帧、画布/锚点、局部 Mask 规则、P0 状态、哈希。
- `runtime_manifest.json`：Alpha 清理后的路径/哈希、图集布局、高/低画质 tier、静态对照视图、地形图集与翻译映射。
- `validator_report.json`：逐项机器检查（`passed/total_checks/failed_checks/failed_ids`），任何失败都非零退出，不生成伪通过。

## 7. 本轮关键约束和未冻结项

- P0 任务书中的逻辑占地/碰撞半径/资源储量/刷新/地形倍率均为 **UNSET** 或明确占位，不写入正式内容包、Schema、地图数据、Catalog Hash、`simulation_version`、网络协议或 AIProfile。
- 所有视觉结果只是 P0 样张：在项目负责人确认实际 Godot 画面之前，不冻结最终美术风格、不批量生产 20 文明/四时代、不删除 `temperate_v1` 旧矢量回退。
- Idle（6 帧）/ Walk（8 帧）帧数与时长是 P0 临时节奏；最终帧数/FPS、建筑三态、资源耗尽帧、水波动画、VFX 完整集与正式低画质简化均在后续批准后扩展。
- 本轮城镇中心只做静态单态样张，未实现/未验证 normal/damaged/constructing 与升级状态；多数环境物件是静态单帧。
- 程序化低模适合验证坐标、相机、尺度、方向、Mask 和图集/引擎导入；最终文化细节、拓扑/UV/权重/动作清洗、无缝过渡与视觉润色仍建议人工美术或经负责人批准的外部 image-to-3D/人工建模支持。

## 8. 资产存储与 Git LFS 建议（本轮未配置）

- 当前 Git LFS 未在该仓库配置跟踪规则；本轮不修改 `.gitattributes`，不提交 `.blend`、原始帧、大 Atlas 或预览 PNG 到普通 Git。
- 后续正式管线建议二选一，由项目负责人确认：
  1. **外部版本化存储**：`.blend`、原始 PNG、HDRI/材质库、音频源放项目专用只读对象存储/版本化归档；仓库只保存脚本、配置、Manifest、哈希与授权记录，CI 按需拉取。
  2. **Git LFS**：为 `*.blend`, `*.blend1`, 原始 `renders/**`, `*.psd` 等设置 LFS，并配置清理/锁定策略；需评估克隆体积、CI 流量、本地缓存与历史大文件迁移。
- 无论哪种方案，均应保留每个源/导出文件 SHA-256、Blender/Godot 版本、生成命令、授权记录与可重建脚本；大型二进制不直接进入普通 Git 历史。

## 9. 真实验证快照（2026-12-22 更新）

本轮实际运行结果（更新时间以本机 `EVIDENCE.md` 为准）：

- 相机标定：`max_ground_projection_error_px=0.000283`、`anchor_projection_error_px=0.000257`、`max_footprint_corner_error_px=0.000254`、`height_scale_error_px=0.000040`，pass。
- 代表性场景 1280×720、32 samples：Eevee 稳定测量 5 次 median `0.7663s`（mean `0.7687s`）；Cycles Metal Apple M5 GPU 3 次 median `3.4707s`（mean `4.4406s`，warm-up 12.6154s 已排除）。结论：迭代优先 Eevee，Cycles 按需高质量成图。
- Godot 4.8 真实运行：21 个关键资源加载通过，TileMapLayer↔`WarfireMapProjection` 最大误差 `0.000000000 px`、529 tiles、8 directions x Idle/Walk 全帧切换 64/64 通过；7 张运行截图（含 1280×720 标准/近景与 960×540 标准）已生成。
- Asset Validator：**88/88 通过**，覆盖 250 个运行时文件、帧/方向完整、RGBA/Alpha、无裁切、局部队色 Mask、树冠透明边缘、过渡对比度、哈希、引用与 Godot 截图/日志标记。
- 快速门禁：本轮最终运行一次 `tools/ci.sh`（快速模式）并得到 `CI QUICK PASSED`，日志 `~/.warfire/smoke/m1-p0-egypt-art-20261221/logs/ci_quick.log`；按要求未运行 `tools/ci.sh --full`。
- 未执行：`tools/ci.sh --full`、真机/人工测试、正式批量生产、LFS 配置、外部素材导入。P0 视觉/风格仍待项目负责人实际查看 Godot 截图后确认。
