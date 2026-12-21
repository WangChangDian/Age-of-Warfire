# Warfire 2.5D Art Pipeline（M1B P0 古埃及技术原型骨架）

> 状态：**P0 PROVISIONAL 技术验证骨架**。本目录只包含可复现的文本脚本、配置、资产任务书与隔离 Godot 原型模板；不是正式内容包，不接入 `game/godot` 启动/战斗流程，不替换 `temperate_v1`，不授权批量生产。

## 1. 范围与原创边界

- 正式美术路线来自 ADR-0019：Orthographic 相机、世界 Yaw 45°、Elevation 30°、2:1 菱形网格、128×64 基准地砖、8 方向、局部 Team Color Mask、透明 RGBA。
- 本轮 P0 样张全部由项目原创 Blender Python 程序化几何/材质生成；生成脚本未读取、引用、嵌入或采样任何参考图、外部模型、照片或第三方贴图。参考图披露：仓库 `art_assets/480p/02_civilizations/egypt/` 当前存在 5 张并行工作流 480p 古埃及参考图（路径、SHA-256 与参考点见 §9.1），其中仅 `egypt_town_center_a1` 参考图在本轮被人工打开作为体量/构图参考点；仓库不存在 `egypt_villager` 参考图目录；全部输出仍为原创程序化几何/材质，未复制或嵌入参考图像素。
- 相机/灯光、Blender 渲染、Alpha 清理、图集打包、Manifest 草案与 Validator 都已脚本化；原始 `.blend`、无损帧、Atlas、预览与截图只保存到本机 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/`，不提交普通 Git。旧目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留：旧 M1B 二进制证据（raw/runtime/screenshots/previews/sources/logs 等）已在后续重跑中被覆盖、无法恢复，仅剩 3 份 `EVIDENCE*.md` 文本快照。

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
└── test_art_pipeline.py                      # 静态自测 + Validator 负向夹具守卫（配置/任务书/脚本/大文件/硬编码日志）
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
OUT="$HOME/.warfire/smoke/m1b-r2-egypt-art-20261222"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
GODOT="/Applications/Godot.app/Contents/MacOS/Godot"

# 0) 仓内静态自测 + Validator 负向夹具（不调用 Blender/Godot，检查配置、任务书、语法、
#    无大文件误入、main.gd 禁止硬编码 atlas_loaded=true；临时目录缺失高/低档图集、
#    错误 cell、缺失 mask、伪造日志标记时 Validator 必须非零失败）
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
#    可选 --m1b-reference-dir / --m1b-r-reference-dir 生成仅评审用的 M1B vs M1B-R 对比图
/usr/bin/python3 tools/art_pipeline/atlas_builder/build_atlases.py \
  --render-dir "$OUT" \
  --m1b-reference-dir "$OUT/previews/m1b_initial_reference" \
  --m1b-r-reference-dir "$HOME/.warfire/smoke/m1-p0-egypt-art-20261221/runtime" \
  2>&1 | tee "$OUT/logs/atlas_build.log"

# 6) 隔离 Godot 4.8 项目：--headless --import + 真实窗口运行并抓取 6 张 clean + 5 张 annotated 截图
./tools/art_pipeline/run_godot_prototype.sh "$OUT" 2>&1 | tee "$OUT/logs/godot_prototype_run.log"

# 7) 机器可读验收（含 clean/annotated 分组、真实加载标记、队色像素与运行时日志门禁）
/usr/bin/python3 tools/art_pipeline/asset_validator/validate_assets.py \
  --render-dir "$OUT" --require-godot-evidence 2>&1 | tee "$OUT/logs/validator.log"
```

`run_godot_prototype.sh` 只把 `tools/art_pipeline/godot_prototype/` 模板、清理后的 runtime PNG、`runtime_manifest.json` 与产品 `map_projection.gd` 的只读副本复制到 smoke 下独立项目；不修改产品工程。运行截图必须在真实 Godot 4.8 运行中通过 `get_viewport().get_texture().get_image()` 捕获，不是 Blender 拼图。

## 6. 输出与 Manifest 结构

典型证据树：

```text
~/.warfire/smoke/m1b-r2-egypt-art-20261222/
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
├── previews/terrain_mosaic_check.png         # 21x21 地表大范围拼接检查（仅评审）
├── previews/m1b_vs_m1b_r_comparison.png      # M1B vs M1B-R 对比（仅评审，非运行时资产）
├── previews/m1b_initial_reference/*.png      # 从 git 0f3d8d3 重渲染的 M1B 对比参考（仅评审）
├── screenshots/01,01b,02,03,04,05_*.png      # 6 张 clean 真实 Godot 4.8 视口截图（无技术说明条）
├── annotated/02,03,04,05,06_*.png            # 5 张技术标定/遮挡/方向/队色标注图
├── logs/*.log                                # 标定/渲染/基准/图集/Godot/Validator/CI 日志
├── camera_calibration.json
├── benchmark.json
├── manifest_draft.json
├── runtime_manifest.json
├── validator_report.json
├── godot_prototype.log
└── EVIDENCE.md                               # 本机证据总说明（状态 IN_REVIEW）
```

- 截图约定：`screenshots/` 只放无大块英文技术说明条的干净真实 Godot 4.8 视口截图（01 标准 1280×720、01b 标准 960×540、02 树遮挡近景、03 建筑遮挡近景、04 八方向 Idle/Walk、05 队色与高/低画质档）；`annotated/` 放同一画面的技术标注版本（02/03/04/05）与 `06_grid_calibration_annotated_1280x720.png` 标定图。Validator 分别校验两组文件清单、尺寸/非空白，并验证 clean 与 annotated 哈希不同。
- 旧目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留，旧 M1B 二进制证据已被覆盖且无法恢复，仅剩 `EVIDENCE.md`、`EVIDENCE_20261221_initial.md`、`EVIDENCE_20261222_pre_final.md` 三份文本快照；不得再向旧目录写入。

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

## 9. 参考图来源记录与真实验证快照（2026-12-22 M1B-R2）

### 9.1 参考图来源记录

仓库 `art_assets/480p/02_civilizations/egypt/` 下真实存在的 5 张并行工作流 480p 参考图如下；`egypt_villager` 参考图目录不存在：

| 仓库相对路径 | SHA-256 | 参考点 |
|---|---|---|
| `art_assets/480p/02_civilizations/egypt/egypt_chariot_archer/references/egypt_chariot_archer_concept_game_0001.png` | `3fd5739575b2024e48783edbb4ca2243b697dbcd6891253cd5c26d29528e52af` | 古埃及战车弓箭手 480p 概念参考（轮廓/服饰/配色参考；非本轮 P0 村民/城镇中心生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_landmark_a4/references/egypt_landmark_a4_concept_game_0001.png` | `ff47b0ceeb63d0768a7055b6fe8e5a600fe8fd0e4c7ea131425f947475f4fd3e` | 古埃及 A4 地标建筑 480p 概念参考（建筑体量参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_royal_guard/references/egypt_royal_guard_concept_game_0001.png` | `383e7b208e5163e72e432bffd98e6066c296b9022ce27e491efec21f2496cffe` | 古埃及王室卫队 480p 概念参考（服饰/配色参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_simple_spearman/references/egypt_simple_spearman_concept_game_0001.png` | `a53e1d650da2d3adc299ed825b584a7e0504a23e761cc8f70b4f8b64ce0b5106` | 古埃及长矛兵 480p 概念参考（轮廓/配色参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_town_center_a1/references/egypt_town_center_a1_concept_game_0001.png` | `f18b8edce23660890625fe9f961597364a1865fe757f782dee6bfed6f9785887` | 古埃及城镇中心 A1 480p 概念参考；**本轮唯一人工打开查看的参考图**，作为体量/构图参考点（退台泥砖基座、围墙角楼、中央门楼、上层屋顶室、棕榈木梁、门旗与院落道具） |

- 本轮 P0 生成脚本（`character_egypt.py`、`assets_egypt.py` 等）未读取、引用、嵌入或采样任何参考图文件；全部几何、材质与动画仍由 Blender Python 程序化原创生成，未复制或嵌入参考图像素；上表仅按仓库真实文件披露来源与参考点，完整说明见新证据 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`。

### 9.2 验证快照

本轮实际运行结果（状态 **IN_REVIEW**，更新时间以本机新证据 `EVIDENCE.md` 为准）：

- 证据目录：新证据 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/`（`IN_REVIEW`）；旧目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留，旧 M1B 二进制证据已被覆盖、无法恢复，仅剩 3 份 `EVIDENCE*.md` 文本快照。
- 相机标定：`max_ground_projection_error_px=0.000283`、`anchor_projection_error_px=0.000257`、`max_footprint_corner_error_px=0.000254`、`height_scale_error_px=0.000040`，pass。
- 代表性场景 1280×720、32 samples：Eevee 5 次 median `0.5995s`（mean `0.6081s`，warm-up 已排除）；Cycles Metal Apple M5 GPU 3 次 median `2.0054s`（mean `1.9885s`，warm-up `3.1952s` 已排除）。结论：迭代优先 Eevee，Cycles 按需高质量成图。
- Mask 阈值收紧：村民 `team_mask` 0.03–0.10，全部 112 帧实测 6.26%–9.95%（最大 `idle/NW/f3` 471/4732=9.954%，≤10.00%）；城镇中心 0.002–0.05，实测 1.32%（1040/78667）。其余阈值未放宽。
- D-002：Godot 4.8 隔离原型分别加载 High/Low 的 beauty+mask 图集并应用 `team_tint.gdshader` 与队色（High 蓝 / Low 红），`QUALITY_TIER_CHECK` 的 `high_atlas_loaded`/`low_atlas_loaded`/`high_mask_loaded`/`low_mask_loaded` 由实际加载、尺寸、`cell_px=256/128`、`display_scale=1.0/2.0`、`filter=linear/nearest` 与 shader 材质校验计算，缺失/不符调用 `_fail`；`05` clean 截图下半区 High/Low 角色真实显示局部队色，Validator 校验蓝/红像素计数。
- D-005：日志改为 `TREE_SORT_KEY_POSITION_CHECK` / `BUILDING_SORT_KEY_POSITION_CHECK` 并注明 `sort_key_position_only_not_pixel_occlusion_assertion`；仅验证 sort-key 位置关系，不是像素级遮挡排序自动断言，遮挡观感由 annotated 截图人工目检。
- Godot 4.8 真实运行：21 个关键资源加载通过，TileMapLayer↔`WarfireMapProjection` 最大误差 `0.000000000 px`、529 tiles、8 方向 x Idle/Walk 全帧切换 64/64；生成 6 张 clean 截图（`screenshots/01,01b,02,03,04,05`）与 5 张 annotated 截图（`annotated/02,03,04,05,06`）。
- Asset Validator：**105/105 通过**（250 runtime files），覆盖图集存在/尺寸/cell/display_scale/filter/mask 哈希、帧/方向完整、RGBA/Alpha、无裁切、局部队色 Mask、棕榈树冠透明边缘、过渡对比、clean/annotated 分组与尺寸/非空白、05 下半区真实队色像素、真实计算 `QUALITY_TIER_CHECK`、sort-key 标记、无失败/无旧遮挡断言标记。
- `test_art_pipeline.py` 通过：静态检查配置阈值/任务书/脚本语法/无大文件误入，并执行 5 个临时目录负向夹具（缺高档图集、缺低档图集、错误 cell、缺 mask、伪造日志标记）均要求 Validator 非零失败；静态守卫禁止 `main.gd` 出现硬编码 `atlas_loaded=true` 字面量。
- 快速门禁：本轮最终运行一次 `tools/ci.sh`（快速模式）并得到 `CI QUICK PASSED`，日志 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/logs/ci_quick.log`；按要求未运行 `tools/ci.sh --full`。
- 状态与边界：**IN_REVIEW**；P0 视觉/风格仍待项目负责人实际查看 clean/annotated 截图与预览后确认；未批量生产、未冻结最终风格、未删除 `temperate_v1` 回退；未修改产品代码/内容包/Schema/协议/地图/A-B-C/ADR/UNSET/`art_assets/**`。未执行：`tools/ci.sh --full`、真机/人工测试、正式批量生产、LFS 配置、外部素材导入。
