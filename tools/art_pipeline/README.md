# Warfire 2.5D Art Pipeline（M1B P0 古埃及技术原型骨架，M1B-R4-A 高保真村民与 Style Kit 样板 IN_REVIEW）

> 状态：**P0 PROVISIONAL 技术验证骨架（IN_REVIEW）**。**2026-12-22 M1B-R4-A 已完成高保真重做古埃及 Age I 村民与共享 Style/Modeling Kit（IN_REVIEW/REWORK，待独立复核；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8））：`style_kit/` 新增 22 材质 × 4 图（BaseColor/Roughness/Normal/AO）1024×1024 原创确定性 PBR 贴图（88 张，每材质实际 4 个 Image Texture 节点）与 Subdivision/Bevel/Solidify/Cloth/Curve 建模辅助；`character_egypt.py` 放弃 Voxel Remesh 最终表面，重做自然 A-Pose 高保真人体/条纹头巾/四层 usekh 宽领/褶裥短裙/凉鞋/编织篮/木柄青铜锄，28 骨骼（16 核心+10 手指+2 布料辅助）；最终 74,418 顶点 / 140,204 三角面 / 273 源部件 / 22 材质，body/team `UVMap` 覆盖率 100%；13 项交付与诊断视图（A-Pose 正背左右、头/手/领细节、工具编篮、材质板、队色区域、游戏视角、线框正/游戏）与 Cycles AO 烘焙；四动作 8 方向 544 帧（Idle8/Walk10/Gather8/Build8），可见高度 Idle 144–155 / Walk 140–156 / Gather 134–160 / Build 134–160 px，局部队色 Mask 5.169%–9.589%（阈值 3%–10% 未放宽）；Validator **308/308**（R3-E 291 项不减/不放宽 + 17 项新增），`test_art_pipeline.py` 负向夹具 **28**（+9），Godot `GODOT_PROTOTYPE_OK clean=6 annotated=6 failures=0`、`DIRECTION_ANIMATION_SWITCH 64/80/64/64`、`QUALITY_TIER_CHECK pass=true`；证据 `~/.warfire/smoke/m1b-r4a-villager-20261222/`（`EVIDENCE.md` SHA-256 `9b218bebad8a31a86843c6e56f68c983d5d79df4891abb40b4c579e1b8fd2792`）；P0 视觉仍待负责人确认，不冻结风格/不批量生产/不进入 P1。M1B-R3-E 已修复复核指出的地表连接硬阶梯/水塘侵入建筑（0.52 格宽平滑连接权重+周期 tangential 波、轴对齐对角水带/3 格沙岸/中央草地，移除压在城镇中心的水塘，全部展示角色/建筑在 dry grass/sand）与 `town_center_views_sheet.png` 的 `MISSING` 面板（先生成/复制 breakdown 预览、sheet 读 runtime entry、新增 `previews/preview_generation_report.json`），Validator v3 291/291、test_art_pipeline 19 负向夹具；最终证据目录 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/` 已全新从零生成（6 clean+6 annotated 真实 Godot 4.8 截图含 07 指南针、18 previews、tools/ci.sh 快速门禁一次通过）；整体仍 **IN_REVIEW**，P0 视觉/风格待项目负责人确认。M1B-R3-A 已修正八方向映射并重做古埃及 Age I 村民（A-Pose、四动作全 8 方向、P01 视图）；M1B-R3-B 已按 P03/B 重做古埃及 Age I 城镇中心（去展示底座/太阳徽记、5×5 视觉 footprint 768×768 画布、P03 全部视图与拆分/材质板）；M1B-R3-C 已按 P06–P11/C 重做地表（3×512 无缝正俯视母版→96 格 128×64 连接瓦片+三地形交汇，Godot 自动连接映射）与自然/资源样张（棕榈 2 变体、灌木/岩石/浆果/金矿 + 正/侧/顶/材质视图）；M1B-R3-D 最终收口完成：全新最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/` 已从零全量生成（6 clean + 6 annotated 真实 Godot 截图含 07 指南针、全部 previews 含 scale_zoom_check 与 M1B-R2 vs M1B-R3 对比、Validator v3 289/289、test_art_pipeline 17 负向夹具、tools/ci.sh 快速门禁通过）；整体状态 **IN_REVIEW**，P0 视觉/风格仍待项目负责人确认。本目录只包含可复现的文本脚本、配置、资产任务书与隔离 Godot 原型模板；不是正式内容包，不接入 `game/godot` 启动/战斗流程，不替换 `temperate_v1`，不授权批量生产。

## 1. 范围与原创边界

- 正式美术路线来自 ADR-0019：Orthographic 相机、世界 Yaw 45°、Elevation 30°、2:1 菱形网格、128×64 基准地砖、8 方向、局部 Team Color Mask、透明 RGBA。
- 本轮 P0 样张全部由项目原创 Blender Python 程序化几何/材质生成；生成脚本未读取、引用、嵌入或采样任何参考图、外部模型、照片或第三方贴图。参考图披露：仓库 `art_assets/480p/02_civilizations/egypt/` 当前存在 5 张并行工作流 480p 古埃及参考图，`docs/烽火纪元美术与架构/文明种类/古埃及/` 存在 5 张古埃及图鉴（路径、SHA-256 与参考点见 §9.1、§9.7 与 `p0_specs/PROMPT_COMPLIANCE_M1B-R3.md`）；任务书所列 `docs/烽火纪元美术与架构/images/02/media/image2.jpg` 已由负责人提交 `47e5cd0`（删除过时效果图像）删除，**不再存在、不再可引用、无需查看**（M1B-R4-A 未重新查看该文件、不伪造查看记录；R3 阶段查看记录仅作历史保留在 PROMPT_COMPLIANCE §1）；仓库不存在 `egypt_villager` 参考图目录，未下载新图；M1B-R4-A 的 Style Kit 贴图与全部帧为原创程序化输出（`texture_manifest.json`: `original_work=true`, `external_pixels_used=false`, `ai_generated_images_used=false`, `reference_images_sampled=false`），未复制或嵌入参考图像素。`art_assets/**` 永久只读（GOV-002/U-D6），未配置 LFS（U-D2 DEFERRED）。
- 相机/灯光、Blender 渲染、Alpha 清理、图集打包、Manifest 草案与 Validator 都已脚本化；原始 `.blend`、无损帧、Atlas、预览与截图只保存到本机工作证据目录（M1B-R3-A 工作目录 `~/.warfire/smoke/m1b-r3-work-20261222/`；最终 R3 证据 `m1b-r3-egypt-art-20261222/`、R4-A 新证据 `m1b-r4a-villager-20261222/`），不提交普通 Git。旧目录 `m1-p0-egypt-art-20261221/`（仅 3 份 EVIDENCE 文本快照）、`m1b-r-egypt-art-20261221/`、`m1b-r2-egypt-art-20261222/`、`m1b-r3-egypt-art-20261222/`、`m1b-r3e-egypt-art-20261222/` 只读保留，不得覆盖或写入。

## 2. 目录结构

```text
tools/art_pipeline/
├── README.md
├── config/p0_egypt_age1.json                 # v3：相机/方向表/四动作/画布/视图/阈值 + style_kit + villager_geometry_contract
├── p0_specs/*/asset_spec.md                  # 8 份 P15 格式 P0 文本任务书
├── p0_specs/PROMPT_COMPLIANCE_M1B-R3.md      # M1B-R3 提示词/规范合规清单（含参考图路径/SHA/参考点）
├── blender_batch_render/
│   ├── camera_rig.py                         # 标准正交相机、灯光、色彩管理与渲染配置
│   ├── mesh_helpers.py                       # 材质/基础网格/骨骼分组/软阴影辅助
│   ├── character_egypt.py                    # 古埃及 Age I 村民（M1B-R4-A 高保真 A-Pose、28 骨骼、Style Kit 贴图、UV、Idle8/Walk10/Gather8/Build8）
│   ├── assets_egypt.py                       # 城镇中心（5×5 视觉 footprint/结构化拆分组）、棕榈、灌木、岩石、浆果、金矿、地表
│   └── render_p0.py                          # 标定/单资产/单动作/单方向/批量/基准/方向投影校验/P01 视图入口
├── style_kit/                                # M1B-R4-A 共享 Style/Modeling Kit：textures.py（22 材质×4 图 1024² 原创 PBR）、materials.py（4 Image Texture 节点/材质）、modeling.py（Subdivision/Bevel/Solidify/Cloth/Curve）
├── terrain_builder/build_terrain_tiles.py    # 无缝正俯视 512 母版 → 2:1 等轴测 128×64 瓦片（48 变体+45 连接+三地形交汇；0.52 格宽平滑权重+周期 tangential 波）
├── atlas_builder/build_atlases.py            # Alpha RGB 外扩、四动作高低图集、视图/方向/队色 Mask、地形/环境预览
├── asset_validator/validate_assets.py        # Validator v3：308 项（方向投影/四动作/帧高/视图/图集/Mask/哈希/Godot 证据 + R4-A 贴图/Image Texture 节点/几何/骨骼/UV/AO 烘焙/源 blend）
├── godot_prototype/
│   ├── project.godot / main.tscn / main.gd   # 隔离 Godot 4.8 原型场景（动态构建，无产品接入）
│   └── team_tint.gdshader                    # 局部 Team Color Mask shader
├── run_godot_prototype.sh                    # 复制模板+运行时资产、导入并抓取真实运行截图
└── test_art_pipeline.py                      # 静态自测 + 28 个 Validator 负向夹具（R3 19 个 + R4-A 9 个：缺贴图/缺文件/0 Image Texture/UV 不足/低面数/缺手指骨/缺部件角色/外部贴图声明/缺 AO 烘焙）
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
- **八方向单一真源（M1B-R3-A 修正 D-007）**：`config/p0_egypt_age1.json`（schema `m1b-p0-egypt-age1-config-v2`）以 `direction_table` 为唯一真源，每方向记录 `grid_vector (di,dj)`、`blender_world_vector (dx,dy)`（`dx=dj, dy=di`，模型本地 `+Y` 为前向）与 `screen_unit_vector (sx,sy)`（屏幕 y 向下，按 2:1 像素尺度归一）；`character_egypt.py` 不再保留重复方向常量，统一 `load_direction_table` 读取。`render_p0.py` 在真实 Orthographic Yaw45/Elev30 相机下用 `bpy_extras.object_utils.world_to_camera_view` 投影 rig 前向并与期望对比（容差 `<=0.5°`），结果写入 `manifest_draft.json`/`runtime_manifest.json` 的 `direction_validation`；Validator 独立重算方向表并校验投影，旧方向表/180° 错表负向夹具必须失败。

| 方向 | 逻辑 grid (di,dj) | Blender world (dx,dy) | 屏幕单位向量 (sx,sy, y↓) | 可见姿态 |
|---|---|---|---|---|
| N | (-1,-1) | (-1,-1) | (0.000000,-1.000000) | 背面 |
| NE | (0,-1) | (-1,0) | (+0.894427,-0.447214) | 背右 |
| E | (+1,-1) | (-1,+1) | (+1.000000,0.000000) | 右侧 |
| SE | (+1,0) | (0,+1) | (+0.894427,+0.447214) | 前右 |
| S | (+1,+1) | (+1,+1) | (0.000000,+1.000000) | 正面 |
| SW | (0,+1) | (+1,0) | (-0.894427,+0.447214) | 前左 |
| W | (-1,+1) | (+1,-1) | (-1.000000,0.000000) | 左侧 |
| NW | (-1,0) | (0,-1) | (-0.894427,-0.447214) | 背左 |

方向视觉证明见 `previews/villager_orientation_reference.png`（逻辑 i/j 轴、屏幕指南针、8 方向箭头、方向表与 N..NW 实际帧）。

## 5. 可复现命令

以下实际输出目录仅是示例，可按日期命名，不提交 Git：

```bash
OUT="$HOME/.warfire/smoke/m1b-r3e-egypt-art-20261222"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
GODOT="/Applications/Godot.app/Contents/MacOS/Godot"

# 0) 仓内静态自测 + 19 个 Validator 负向夹具（不调用 Blender/Godot；检查 v2 配置方向表/四动作/视图契约、
#    任务书/合规清单/语法/无大文件误入；禁止旧方向常量/重复帧数/硬编码 atlas_loaded=true/硬编码 PASS；
#    临时目录缺高档图集、缺低档图集、错误 cell、缺 mask、伪造日志、旧方向表、180°错表、错帧数、缺动作、缺视图均须失败）
/usr/bin/python3 tools/art_pipeline/test_art_pipeline.py

# 1) 相机、2:1 网格、锚点、2x2 footprint 与 1 单位高度标定（1280x720）
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode calibrate --output "$OUT" --samples 24 2>&1 | tee "$OUT/logs/calibration.log"

# 2) P0 样张批量渲染；也支持单个资产/动作/方向重渲染，例如：
#    --mode assets --asset villager --action gather --direction N（动作可选 idle/walk/gather/build）
#    本轮 M1B-R3-B 城镇中心单资产命令（768x768 5x5 视觉 footprint + P03 视图/拆分组/材质板）：
"$BLENDER" --background --factory-startup \
  --python tools/art_pipeline/blender_batch_render/render_p0.py -- \
  --mode assets --asset town_center --output "$OUT" --samples 24 2>&1 | tee "$OUT/logs/town_center_assets.log"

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

# 5) Alpha 清理、复制运行时资源、打包四动作高/低图集、P01 视图、地形条带与预览图
#    最终收口增加 --m1b-r2-reference-dir（只读上一轮 R2 runtime）生成 M1B-R2 vs M1B-R3 对比预览
/usr/bin/python3 tools/art_pipeline/atlas_builder/build_atlases.py \
  --render-dir "$OUT" \
  --m1b-r2-reference-dir "$HOME/.warfire/smoke/m1b-r2-egypt-art-20261222/runtime" \
  2>&1 | tee "$OUT/logs/atlas_build.log"

# 6) 隔离 Godot 4.8 项目：--headless --import + 真实窗口运行并抓取 6 张 clean + 6 张 annotated 截图
./tools/art_pipeline/run_godot_prototype.sh "$OUT" 2>&1 | tee "$OUT/logs/godot_prototype_run.log"

# 7) Validator v3 机器可读验收（方向三向量+投影/四动作/帧高/视图/图集/Mask/clean+annotated/队色像素/运行时日志门禁）
/usr/bin/python3 tools/art_pipeline/asset_validator/validate_assets.py \
  --render-dir "$OUT" --require-godot-evidence 2>&1 | tee "$OUT/logs/validator.log"
```

`run_godot_prototype.sh` 只把 `tools/art_pipeline/godot_prototype/` 模板、清理后的 runtime PNG、`runtime_manifest.json` 与产品 `map_projection.gd` 的只读副本复制到 smoke 下独立项目；不修改产品工程。运行截图必须在真实 Godot 4.8 运行中通过 `get_viewport().get_texture().get_image()` 捕获，不是 Blender 拼图。

## 6. 输出与 Manifest 结构

典型证据树（最终全量证据目录 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`；此前 R3-D `m1b-r3-egypt-art-20261222/`、工作目录 `m1b-r3-work-20261222/` 与旧目录只读保留）：

```text
~/.warfire/smoke/m1b-r3e-egypt-art-20261222/
├── sources/*.blend                           # 可编辑 Blender 源（本机，不入 Git）
├── raw/                                      # 原始透明 RGBA 帧/静态样张
│   ├── units/egypt/age_01/villager/{idle,walk,gather,build}/...
│   └── villager_views/*.png                  # P01/P14/P15 A-Pose/细节/道具/材质/游戏视图
├── runtime/                                  # Alpha RGB 外扩后的运行时副本
│   ├── atlases/villager_{idle,walk,gather,build}_{high,low}.png
│   ├── atlases/villager_{idle,walk,gather,build}_mask_{high,low}.png
│   ├── atlases/terrain_atlas.png             # 96 x 128x64 横向条带（12288x64）
│   ├── terrain_topdown/{sand,grass,shallow_water}.png  # 512x512 无缝正俯视母版
│   ├── terrain/*.png                         # 96 张 128x64 菱形瓦片（基础变体/连接/三地形交汇）
│   ├── villager_views/*.png                  # 9 项交付视图（含 team_mask_regions）
│   ├── buildings/egypt/age_01/town_center/   # 768 game/mask/shadow + front/back/left/right/plan + breakdown + materials + mask_regions + breakdown/*.png
│   ├── units/egypt/age_01/villager/...       # 单帧 + local mask
│   ├── environment/{palm_tree,desert_shrub,rock,berry_bush,gold_mine}/ # sprite/shadow/layers + variant + views/*.png
├── previews/asset_contact_sheet.png
├── previews/villager_{idle,walk,gather,build}_8dirs.png   # 严格 N,NE,E,SE,S,SW,W,NW 顺序
├── previews/villager_orientation_reference.png            # 逻辑 i/j 轴、指南针、8 方向箭头与实际帧
├── previews/villager_views_sheet.png                      # A-Pose/细节/道具/材质/Mask/游戏视角汇总
├── previews/town_center_views_sheet.png                   # P03 城镇中心全部视图/拆分/材质/队色汇总（6 组 breakdown 完整可见，无 MISSING）
├── previews/town_center_breakdown.png                     # 6 组结构拆分（仅评审）
├── previews/town_center_materials.png                     # 12 材质细节板（带标签，仅评审）
├── previews/terrain_topdown_masters.png      # 512 无缝母版 + 2x2 平铺检查
├── previews/terrain_tile_samples.png         # 96 张 128x64 瓦片（含 45 连接 + 三地形交汇）
├── previews/terrain_mosaic_check.png         # 21x21 与 Godot 同映射拼接检查（连续平滑水岸、无格线/棋盘/硬阶梯）
├── previews/terrain_triple_junction_sample.png # 三地形交汇样张
├── previews/environment_views_sheet.png      # 棕榈/灌木/岩石/浆果/金矿 正/侧/顶+材质细节
├── screenshots/01,01b,02,03,04,05_*.png      # 6 张 clean 真实 Godot 4.8 视口截图（无技术说明条）
├── annotated/02,03,04,05,06,07_*.png         # 6 张技术标定/遮挡/方向/队色/指南针标注图
├── previews/scale_zoom_check.png             # 近1.50x/标准1.00x/远0.65x 可读性（Godot 捕获合成）
├── previews/m1b_r2_vs_m1b_r3_comparison.png  # M1B-R2 vs M1B-R3 对比（仅评审，非运行时资产）
├── previews/preview_generation_report.json   # 预览生成报告（missing=[]/missing_panels=[]/required_previews_present）
├── logs/*.log                                # 标定/渲染/基准/图集/Godot/Validator/自测/校验日志
├── camera_calibration.json
├── benchmark.json
├── manifest_draft.json                       # v2：direction_table/direction_validation/四动作/视图清单
├── runtime_manifest.json                     # v2：运行时哈希/图集/视图/方向校验
├── validator_report.json                     # v3：291 checks（M1B-R3-E 最终收口运行）
├── godot_prototype.log
└── EVIDENCE.md                               # 最终证据总说明（状态 IN_REVIEW）
```

- 旧目录 `m1-p0-egypt-art-20261221/`（仅 3 份 EVIDENCE 文本快照）、`m1b-r-egypt-art-20261221/`、`m1b-r2-egypt-art-20261222/` 只读保留，不得写入或覆盖；旧 M1B 二进制证据已被覆盖且无法恢复。
- `manifest_draft.json`（v2）：原始渲染入口、方向表与真实投影校验、方向/帧、画布/锚点、P01 视图清单、局部 Mask 规则、P0 状态、哈希。
- `runtime_manifest.json`（v2）：Alpha 清理后的路径/哈希、四动作高/低图集布局、P01 视图、静态对照视图、方向表与投影验证、地形图集与翻译映射。
- `validator_report.json`（v3）：逐项机器检查（`passed/total_checks/failed_checks/failed_ids`），任何失败都非零退出，不生成伪通过。

## 7. 本轮关键约束和未冻结项

- P0 任务书中的逻辑占地/碰撞半径/资源储量/刷新/地形倍率均为 **UNSET** 或明确占位，不写入正式内容包、Schema、地图数据、Catalog Hash、`simulation_version`、网络协议或 AIProfile。
- 所有视觉结果只是 P0 样张：在项目负责人确认实际 Godot 画面之前，不冻结最终美术风格、不批量生产 20 文明/四时代、不删除 `temperate_v1` 旧矢量回退。
- 村民四动作（M1B-R3-A P0 PROVISIONAL）：Idle 8f @8 FPS（125ms）、Walk 10f @10 FPS（100ms）、Gather 8f @8 FPS（125ms）、Build 8f @8 FPS（125ms），各 8 方向；provisional 事件帧仅元数据，不影响玩法/模拟。最终帧数/FPS、Attack/Hurt/Death、建筑三态、资源耗尽帧、水波动画、VFX 完整集与正式低画质简化均为 UNSET / BACKLOG。
- M1B-R3-A 已重做村民与方向映射；M1B-R3-B 已重做城镇中心（去展示底座/太阳徽记、5×5 视觉 footprint、P03 全视图/拆分组/材质板）；M1B-R3-C 已重做地表与自然/资源样张：3 张 512×512 无缝正俯视母版→96 张 128×64 菱形瓦片（每地形 16 宏变体=48 + 2 旧过渡 + 3 对×15 连接=45 + 三地形交汇 1），Godot `_terrain_type`/`_terrain_tile_name` 自动连接映射（`TERRAIN_AUTOTILE_CHECK` 三种连接边均使用、529 cells、ok=true），21×21/1280×720/960×540 无可辨格线/棋盘；棕榈 2 变体（节纹树干/三圈羽叶/椰枣），沙漠灌木/岩石/浆果/金矿各重做并输出正/侧/顶+材质细节 4 视图（5 资产共 20 张 384×384）与 `previews/environment_views_sheet.png`。M1B-R3-D/E 已完成 Godot 07 指南针/近标准远三档缩放/6 clean+6 annotated 与最终全量证据；M1B-R3-E 进一步修复地表连接硬阶梯/水塘侵入与视图表 MISSING（见 §9.6）；道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、4–8 全棕榈变体、环境/资源变体/耗尽态列 BACKLOG。
- M1B-R3-B 城镇中心为静态单态 normal P0 样张（768×768、锚点 (384,560)、front_axis=local_+Y、5×5 视觉 footprint 基线 640×320 px 菱形、逻辑 footprint UNSET、独立接触阴影、仅两条门旗为队色 Mask 实测 1.42%）；normal/damaged/constructing 三态、时代升级外观与建造动画均为 BACKLOG，未实现；已移除旧展示底座与太阳徽记。多数环境物件仍是静态单帧。
- **M1B-R4-A（IN_REVIEW/REWORK，P0 高保真角色样板；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8））**：`style_kit/` 22 材质×4 图 1024×1024 原创确定性 PBR 合成（88 张，存 smoke 不入 Git），每材质 4 个 Image Texture 节点；村民 74,418 顶点/140,204 三角面/273 源部件/28 骨骼、UV 100%、四动作 8 方向 544 帧、Mask 5.169%–9.589%、13 视图、Cycles AO 烘焙 2.0624 s、全量渲染 53.90 s；Validator 308/308、负向夹具 28；Godot 6 clean + 6 annotated、`DIRECTION_ANIMATION_SWITCH 64/80/64/64`、`QUALITY_TIER_CHECK pass=true`。仍是程序化 P0 样张：高保真方向明显升级但未获负责人视觉验收，不冻结风格/不批量生产/不进入 P1；生产级角色仍建议人工雕刻/重拓扑/手绘贴图或经批准的 Image-to-3D+人工清理路线。
- 程序化低模适合验证坐标、相机、尺度、方向、Mask 和图集/引擎导入；M1B-R3-E 已用更宽平滑连接权重+轴对齐水岸带改善过渡，但最终文化细节、拓扑/UV/权重/动作清洗与视觉润色仍待负责人验收/外部工具批准。

## 8. 资产存储与 Git LFS 建议（本轮未配置）

- 当前 Git LFS 未在该仓库配置跟踪规则；本轮不修改 `.gitattributes`，不提交 `.blend`、原始帧、大 Atlas 或预览 PNG 到普通 Git。
- 后续正式管线建议二选一，由项目负责人确认：
  1. **外部版本化存储**：`.blend`、原始 PNG、HDRI/材质库、音频源放项目专用只读对象存储/版本化归档；仓库只保存脚本、配置、Manifest、哈希与授权记录，CI 按需拉取。
  2. **Git LFS**：为 `*.blend`, `*.blend1`, 原始 `renders/**`, `*.psd` 等设置 LFS，并配置清理/锁定策略；需评估克隆体积、CI 流量、本地缓存与历史大文件迁移。
- 无论哪种方案，均应保留每个源/导出文件 SHA-256、Blender/Godot 版本、生成命令、授权记录与可重建脚本；大型二进制不直接进入普通 Git 历史。

## 9. 参考图来源记录与真实验证快照（2026-12-22 M1B-R3-A）

### 9.1 参考图来源记录

仓库 `art_assets/480p/02_civilizations/egypt/` 下真实存在的 5 张并行工作流 480p 参考图如下；`egypt_villager` 参考图目录不存在：

| 仓库相对路径 | SHA-256 | 参考点 |
|---|---|---|
| `art_assets/480p/02_civilizations/egypt/egypt_chariot_archer/references/egypt_chariot_archer_concept_game_0001.png` | `3fd5739575b2024e48783edbb4ca2243b697dbcd6891253cd5c26d29528e52af` | 古埃及战车弓箭手 480p 概念参考（轮廓/服饰/配色参考；非本轮 P0 村民/城镇中心生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_landmark_a4/references/egypt_landmark_a4_concept_game_0001.png` | `ff47b0ceeb63d0768a7055b6fe8e5a600fe8fd0e4c7ea131425f947475f4fd3e` | 古埃及 A4 地标建筑 480p 概念参考（建筑体量参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_royal_guard/references/egypt_royal_guard_concept_game_0001.png` | `383e7b208e5163e72e432bffd98e6066c296b9022ce27e491efec21f2496cffe` | 古埃及王室卫队 480p 概念参考（服饰/配色参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_simple_spearman/references/egypt_simple_spearman_concept_game_0001.png` | `a53e1d650da2d3adc299ed825b584a7e0504a23e761cc8f70b4f8b64ce0b5106` | 古埃及长矛兵 480p 概念参考（轮廓/配色参考；非本轮 P0 生成输入） |
| `art_assets/480p/02_civilizations/egypt/egypt_town_center_a1/references/egypt_town_center_a1_concept_game_0001.png` | `f18b8edce23660890625fe9f961597364a1865fe757f782dee6bfed6f9785887` | 古埃及城镇中心 A1 480p 概念参考；M1B-R2/M1B-R3-B 人工打开查看，作为体量/构图/配色参考点（退台泥砖基座、围墙角楼、中央门楼、上层屋顶室、棕榈木梁、门旗与院落道具）；输出为原创程序化几何/材质，未复制/嵌入像素 |

- 本轮 P0 生成脚本（`character_egypt.py`、`assets_egypt.py` 等）未读取、引用、嵌入或采样任何参考图文件；全部几何、材质与动画仍由 Blender Python 程序化原创生成，未复制或嵌入参考图像素；上表仅按仓库真实文件披露来源与参考点。

M1B-R3-A 追加的必读古埃及图鉴参考（只作造型/文化/配色/材质参考，生成脚本不读取/嵌入；其中 2 张本轮人工打开查看）：

| 仓库相对路径 | SHA-256 | 参考点 |
|---|---|---|
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明RTS设定图鉴-1.png` | `bd979b1e42eff2033061899f966b910312546b8381f2ef622c3880f3ca2f2a8a` | 古埃及 RTS 设定图鉴；配色/服饰参考（未人工打开） |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明图鉴：尼罗河王朝盛景.png` | `850013a410a3bd8e7f46b3179bbd02f871be22fee1c0206158f241132e5f5812` | 尼罗河王朝服色/宽领/头巾母题（未人工打开） |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明战略游戏百科海报-1.png` | `5059c74d1231806123cdae4a2da43f41971edd6884a78360dec9affd110973e2` | Age I–IV 演化与 Age I 聚落参考（未人工打开） |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明策略游戏设定图鉴.png` | `dcf42316991d1da2e5e7f6068cbc89f18f94ea5e8a402712a546fb4807d12d` | **本轮人工打开查看**：主色方案（砂岩金/深蓝/赭红/亚麻白）、Age I 聚落/农民造型、8 方向 N..NW 与 8–12 FPS 动作帧口径 |
| `docs/烽火纪元美术与架构/文明种类/古埃及/埃及文明战略游戏资产图景.png` | `b07ec9fe632ad59794cd995c41208b0cc2cde60a95f534fbdf0f6d0cbb23dfc4` | 资产图景/材质层次参考（未人工打开） |
| `docs/烽火纪元美术与架构/images/02/media/image2.jpg`（**已删除**，负责人提交 `47e5cd0`） | `87ddf9892a856b08b7117e599507499dd3dce69340b4940bbfac4b5136b47d94`（删除前历史记录） | **历史记录（R3 阶段曾人工打开查看）**：古埃及文明图鉴（主色/头饰/宽领/Age I 聚落/8 方向与 8–12 FPS 说明）；**文件已删除，不再可引用/无需查看** |

完整合规映射、参考点与未完成项见 `p0_specs/PROMPT_COMPLIANCE_M1B-R3.md` 与本机工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/`。

### 9.2 验证快照（M1B-R3-A，工作证据目录，状态 IN_REVIEW）

本轮实际运行结果（状态 **IN_REVIEW**；最终全量证据见 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/EVIDENCE.md`）：

- 证据目录：工作目录 `~/.warfire/smoke/m1b-r3-work-20261222/`；旧目录只读保留（`m1-p0-egypt-art-20261221/` 仅 3 份 EVIDENCE 文本快照；`m1b-r-egypt-art-20261221/`；`m1b-r2-egypt-art-20261222/`）。
- 方向修正（D-007）：`config` v2 `direction_table` 单一真源；`character_egypt.py` 删除重复 `DIRECTION_VECTORS`/`ANIMATION_FRAME_COUNTS`；`render_p0.py` 实测 8 方向投影 `max_angle_error_deg=0.0`（容差 `0.5°`），`pass=true`；`previews/villager_orientation_reference.png` 目检确认 N=背面、S=正面、E=右侧、W=左侧，`previews/villager_{idle,walk,gather,build}_8dirs.png` 严格 N..NW 顺序。
- 摄像机标定：`max_ground_projection_error_px=0.000283`、`anchor_projection_error_px=0.000257`、`max_footprint_corner_error_px=0.000254`、`height_scale_error_px=0.000040`，pass。
- 村民重做：自然 A-Pose、16 骨骼、体素融合连续皮肤 + 平滑权重；贴合头巾、四层 usekh 宽领、褶裥短裙/侧裹/蓝前板、凉鞋、编篮、锄具；总高 `1.78` 世界单位；34 帧/方向 × 8 方向 = 272 Beauty + 272 Mask 帧；Mask 阈值保持 `0.03–0.10`，全 272 帧实测 **4.97%–9.88%**（最小 `gather/S/f5`，最大 `idle/E/f4`）；帧高实测 **129–160 px**（目标 128–160）；四动作 Idle 8/Walk 10/Gather 8/Build 8。
- 高低图集：4 动作 × high(256 cell,1.0,linear)/low(128 cell,2.0,nearest) × beauty+mask = 16 张 + 地形 1 张；`runtime_files=578`。P01 视图 9 项（front/back/left/right/head_collar_detail/tool_basket_detail/material_palette/team_mask_regions/game_view_pose）全部生成并入 Manifest/Validator；`previews/villager_views_sheet.png` 汇总。
- 代表性 1280×720、32 samples 基准：Eevee 5 次 median `0.6507s`（mean `0.6500s`，warm-up `0.5916s` 已排除）；Cycles Metal Apple M5 GPU 3 次 median `2.1081s`（mean `2.1326s`，warm-up `3.3729s` 已排除）。与 M1B-R2（`0.5995s` / `2.0054s`）相比 Eevee 约 +8.5%、Cycles Metal 约 +5.1%，主要来自更复杂村民几何/四动作与 512 视图渲染；不隐藏退化。
- Godot 4.8 真实运行（隔离原型）：`ASSET_IMPORT_LOAD_CHECK ok=true`（checked 计数随四动作图集增加）、`DIRECTION_ANIMATION_SWITCH idle_changes=64 idle_expected=64 walk_changes=80 walk_expected=80 gather_changes=64 gather_expected=64 build_changes=64 build_expected=64 ok=true`、`GODOT_ISO_CALIBRATION` 误差 0 `/ 529 tiles`、`QUALITY_TIER_CHECK` 由真实加载/尺寸/cell/scale/filter/shader 计算、`GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`（M1B-R3-A 快照）；最终 M1B-R3-D 收口为 6 clean + 6 annotated（含 07 方向指南针与三档缩放）。
- Asset Validator v3：**158/158 通过**（578 runtime files），覆盖方向 schema/三向量/投影（含 8 方向逐项）、四动作×8 方向帧数/高度/无裁切/Mask 3–10%、高低图集尺寸/cell/scale/filter/哈希、P01 视图 9 项、Godot clean/annotated 分组、05 下半区队色像素、真实 `QUALITY_TIER_CHECK`、sort-key 标记与落盘哈希。
- `test_art_pipeline.py`：`ART_PIPELINE_SELFTEST_OK checks=passed negative_fixtures=10`（含旧方向表、180° 错表、错帧数、缺动作、缺视图，以及缺高档图集、缺低档图集、错误 cell、缺 mask、伪造日志标记）；静态守卫禁止旧方向常量/重复帧数/硬编码 `atlas_loaded=true`/硬编码 PASS。
- 边界与状态：**IN_REVIEW**；P0 视觉/风格仍待项目负责人查看实际渲染/Godot 画面后确认；未批量生产、未冻结最终风格、未删除 `temperate_v1` 回退；未修改 `game/**`、内容包、Schema/协议/测试/地图/A-B-C/ADR/UNSET/`art_assets/**`。未运行 `tools/ci.sh` 或 `--full`（按任务要求留给任务 E 最终一次）；未执行真机/人工测试、正式批量生产、LFS 配置、外部素材导入。未完成项：城镇中心/地表/植被/资源重做（任务 C）、Godot 07 指南针/三档缩放/最终全量证据（任务 D/E）、Attack/Hurt/Death 等 BACKLOG。

### 9.3 M1B-R3-B 城镇中心验证快照（2026-12-22，状态 IN_REVIEW）

- 资产：古埃及 Age I 城镇中心按 P03/B 重做（泥砖行政院/院落、收分围墙与角楼/雉堞、中央门楼/深门洞/木门/台阶、退台主厅+上层屋顶室、棕榈木屋顶梁、木柱门廊、蓝/绿松石/赭红条纹遮阳棚与垂幔、两条门旗、陶罐/编篮/亚麻袋/木箱）；移除旧展示底座与门楣太阳徽记，改为围墙内贴地同材质院落地面；无方尖碑/塔门/多柱大厅/巨型神庙主视觉。
- 画布/锚点/朝向/占地：**768×768**、锚点 **(384, 560)**、`front_axis=local_+Y`；`visual_footprint_cells=[5,5]`（640×320 px 菱形，5×5 推荐基线）、`visual_footprint_status=PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA`、`logical_footprint=UNSET`；总高 `3.6855` 世界单位；主 sprite alpha bbox `(94,207,674,704)`（宽 580、高 497 px，位于 5×5 菱形与留白内）；接触阴影独立 `town_center_shadow.png`（768×768 半透明）；队色仅两条门旗，Mask 实测 **1.42%**（2557/179973，阈值 0.002–0.05 保持不变）。
- P03 视图：front/back/left/right/plan 正交 512×512；结构拆分 `breakdown` 1920×1360（6 个 640×640 raw panel：walls/gate/main_hall/roof_beams/awning/props）；材质板 `materials` 768×512（12 种共享材质）；`team_mask_regions` 1024×512；`previews/town_center_views_sheet.png`、`previews/town_center_breakdown.png`、`previews/town_center_materials.png`；Manifest 记录 `views`/`preview_sheets`/`front_axis`/footprint 字段。
- 校验：Blender `--mode assets --asset town_center --samples 24` 全量成功；`atlas_builder` → `runtime_files=589 atlases=17`；Godot 4.8 隔离原型重新运行 `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`（`01/01b/03/06` 已适配 5×5 建筑且不裁切；`06` gold 菱形改为 5×5 视觉占位并标明逻辑 UNSET；`03` 仅 sort-key 位置检查）；Asset Validator v3 **169/169 PASS**；`test_art_pipeline.py` 通过（`negative_fixtures=14`，新增缺城镇视图/旧 canvas/缺 mask/错误 footprint 负向夹具与禁太阳徽记/展示底座/旧 3×3 文案静态守卫）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。
- 状态：**IN_REVIEW**；静态单态 normal，三态/升级/建筑动画与生产级拓扑/UV 列 BACKLOG；未批量生产/未冻结风格；未运行 `tools/ci.sh` 或 `--full`（留任务 E 最终一次）；工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/EVIDENCE_M1B-R3-B.md`；旧目录只读保留。

### 9.4 M1B-R3-C 地表与自然/资源验证快照（2026-12-22，状态 IN_REVIEW）

- 地表：`terrain_builder/build_terrain_tiles.py` 生成 `sand`/`grass`/`shallow_water` 三张 **512×512** 周期无缝正俯视母版（`raw/terrain_topdown/`，seam 指标≈内部相邻像素差，见 `logs/terrain_assets.log`）；按 4×4 宏单元（每地形 16 个基础变体=48 张）转换为 **128×64** RGBA 菱形瓦片；另生成 `grass_sand`/`sand_water`/`grass_water` 各 mask 01–15 共 **45 张连接瓦片**（直边 4 / 外角 4 / 内角 2 / T 形 4 / 十字 1；单侧叠加连续波浪遮罩，边界匹配高优先级邻居）+ 2 张旧左右过渡样张 + 1 张 `triple_junction_sand_grass_water` = **96 格**，地形图集单行水平条带 **12288×64**（保持 128×64 基准与横向 strip 结构、扩展列/清单）。预览：`terrain_topdown_masters.png`、`terrain_tile_samples.png`、`terrain_mosaic_check.png`（21×21 与 Godot 同映射）、`terrain_triple_junction_sample.png`。
- Godot 自动连接：`main.gd` `_terrain_type(i,j)`（水带/水塘/沙带/草地，优先级 grass<sand<water）+ `_terrain_tile_name(i,j)` 四邻边 bitmask（bit0=(i-1,j)、bit1=(i,j-1)、bit2=(i+1,j)、bit3=(i,j+1)）选择基础宏变体或连接瓦片；`TERRAIN_AUTOTILE_CHECK base_cells=469 grass_sand_edges=23 sand_water_edges=21 grass_water_edges=16 used_cells=529 ok=true`；标准 1280×720/960×540 截图与 21×21 拼接目检无格线/棋盘/菱形边框；TileMapLayer↔WarfireMapProjection 标定误差保持 0 / 529 tiles。
- 自然/资源：棕榈树重做节纹树干（14 段+13 环+叶鞘/根盘）与三圈 21 片羽叶/椰枣，`variant_a`/`variant_b` 两个轻微变体，保持 384×448/(192,392) 四图层同锚点；沙漠灌木（9 主茎+27 侧枝+约 108 片叶簇+干穗）、岩石（6 主岩块+7 碎石四色风化砂岩）、浆果丛（26 叶簇+4 核心+56 颗红/橙/紫红浆果）、金矿（7 暗岩/赭岩+石英块/脉+14 金块+4 金脉，明显区别于普通岩石）均保持 256×256/(128,192)、独立软阴影、无裁切；5 资产各输出 front/side/top/material_detail 4 张 384×384 视图（共 20 张）与 `previews/environment_views_sheet.png`。
- 校验：Blender 分别执行 `--mode assets --asset terrain|palm_tree|desert_shrub|rock|berry_bush|gold_mine --samples 20` 全量成功；`atlas_builder` → `runtime_files=699 atlases=17`；Godot `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`；Asset Validator v3 **287/287 PASS**（含母版 512/seam 指标、96 瓦片、连接契约/覆盖/边缘语义/三地形交汇、5 资产×4 视图、棕榈两变体、既有全部检查）；`test_art_pipeline.py` 通过（`negative_fixtures=16`，新增 `missing_connection_tile`、`missing_env_view` 与静态守卫 96 格/连接契约/视图契约/terrain_builder/Godot autotile 文案）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。
- 状态：**IN_REVIEW**；未批量生产/未冻结风格；未改 `game/**`/内容包/Schema/协议/A-B-C/P00–P15/ADR/UNSET/`art_assets/**`/`temperate_v1`；未运行 `tools/ci.sh` 或 `--full`（留任务 E 最终一次）；工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/EVIDENCE_M1B-R3-C.md`；旧目录只读保留。BACKLOG：道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、4–8 全棕榈变体、环境/资源变体与耗尽态、逻辑地形映射 UNSET。

### 9.5 M1B-R3-D 最终收口快照（2026-12-22，状态 IN_REVIEW）

- 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/` 全新从零全量生成（`sources/`、`raw/`、`runtime/`、`previews/`、`screenshots/`、`annotated/`、`logs/`、Manifest、Validator、`EVIDENCE.md`）；工作目录 `m1b-r3-work-20261222/` 与更早目录只读保留未覆盖。
- Godot 4.8 真实运行：clean 6 张（01 1280×720、01b 960×540、02、03、04、05）+ annotated 6 张（02、03、04、05、06 5×5 金色占位逻辑 UNSET、`07_orientation_compass_annotated_1280x720.png` 网格 i/j 轴/屏幕指南针/8 方向箭头/8 方向实际帧）；`ORIENTATION_COMPASS_CHECK order=N,NE,E,SE,S,SW,W,NW n_up=true s_down=true e_right=true w_left=true ok=true`；`SCALE_ZOOM_CHECK near=1.50 standard=1.00 far=0.65 captures=3 ok=true`；`TERRAIN_AUTOTILE_CHECK base_cells=469 grass_sand_edges=23 sand_water_edges=21 grass_water_edges=16 used_cells=529 ok=true`；`ASSET_IMPORT_LOAD_CHECK ok=true checked=29 failures=0`；`DIRECTION_ANIMATION_SWITCH idle=64 walk=80 gather=64 build=64 ok=true`；`QUALITY_TIER_CHECK ... pass=true`；`GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`。
- 预览：`previews/` 共 18 项（含 asset_contact_sheet、villager_{idle,walk,gather,build}_8dirs、villager_views_sheet、villager_orientation_reference、town_center_views_sheet/breakdown/materials、environment_views_sheet、terrain_topdown_masters/tile_samples/mosaic_check/triple_junction_sample、scale_zoom_check、m1b_r2_vs_m1b_r3_comparison（REVIEW ONLY - NOT RUNTIME ASSET，不写入 runtime_manifest））。
- 性能（最终目录 1280×720/32 samples）：Eevee 5 次 median **0.7282s**（M1B-R2 0.5995s，约 +21.5%）；Cycles Metal 3 次 median **2.3258s**（M1B-R2 2.0054s，约 +16.0%）；warm-up 排除，退化如实记录（场景新增 5×5 城镇中心/四动作村民/2 变体棕榈/96 瓦片等资产）。
- 校验：Asset Validator v3 **289/289 PASS**（`runtime_files_checked=699`；新增 07 指南针、scale_zoom/comparison previews 引用检查、orientation/zoom 日志标记、comparison 不得写入 runtime_manifest 检查）；`test_art_pipeline.py` 通过（`negative_fixtures=17`，新增缺 annotated/07 夹具）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过；`tools/ci.sh` 快速门禁仅运行一次并得到 `CI QUICK PASSED`（日志 `logs/ci_quick.log`），未运行 `--full`。
- 状态：**IN_REVIEW**；P0 视觉/风格待项目负责人确认；未冻结风格、未批量生产、未改 `game/**`/内容包/Schema/协议/地图/A-B-C/P00–P15/ADR/UNSET/`art_assets/**`/`temperate_v1`；未提交二进制/未配 LFS；建筑三态、Attack/Hurt/Death、4–8 全棕榈变体、道路桥水岸等 BACKLOG；旧 M1B 二进制证据丢失（仅剩 3 份 EVIDENCE 文本快照，如实披露）。证据 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/EVIDENCE.md`。

### 9.6 M1B-R3-E 修复收口快照（2026-12-22，状态 IN_REVIEW）

- 触发问题：D-015 地表连接瓦片边界硬阶梯/大三角拼块、水塘压入 5×5 城镇中心右下/入口与红队村民脚下；D-016 `previews/town_center_views_sheet.png` 左下显示 `MISSING: previews/town_center_breakdown.png`（先生成 views sheet 后 copy 预览的顺序缺陷）。
- 修复：
  - `terrain_builder/build_terrain_tiles.py` 连接权重改为 **0.52 格宽** `connection_overlay_weight` + 周期 tangential 波（masked edge=1、far edge=0，相邻同 mask 边界周期连续；legacy transition/triple junction 同步平滑化）；仍保留 3×512 母版→96 张 128×64 瓦片（48 基础+45 连接+2 旧过渡+1 三地形交汇）与 12288×64 图集条带契约。
  - `godot_prototype/main.gd` 与 `atlas_builder` `_terrain_type` 同步为轴对齐对角带：`j<=-6` 右上浅水带 → `j=-5..-3` 沙岸 → `j=-2..8` 中央草地 → `j>=9` 左下浅水；移除旧斜线水带/圆形水塘；城镇中心 (1,1)、5×5 视觉 footprint 与所有展示村民/棕榈/金矿/岩石/灌木/浆果/道具均落在 dry grass/sand；01/01b/03/06/scale_zoom 与 21×21 mosaic 边界连续平滑无 tile 级阶梯/硬三角/硬菱形边。
  - `build_atlases.py` 先生成/`shutil.copy2` breakdown 预览再生成 `town_center_views_sheet.png`；sheet 读取 runtime breakdown entry；新增 `previews/preview_generation_report.json`（missing/missing_panels/breakdown_source/required_previews_present）。
  - Validator 新增 `terrain_connection_smoothness`（软过渡面积 ≥0.18、最大局部权重梯度 ≤0.34、masked edge 均值 ≥0.80、平行 unmasked 边缝剖面 ≤0.065）与 `preview_generation_report`；`test_art_pipeline.py` 新增 `hard_step_connection_tile`、`stale_preview_report` 负向夹具（总 19）及顺序/字段/轴对齐分类静态守卫。
- 最终证据 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/` 全新从零生成：`test_art_pipeline` 通过（19 负向）；calibrate `max_ground_error_px=0.000283/anchor_error_px=0.000257`；assets 全量成功（villager 544 帧 53.02s、terrain 96/3）；benchmark 32：Eevee median **0.7545s** / Cycles Metal median **2.1656s**；`atlas_builder` `runtime_files=699 atlases=17`；Godot `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`、`TERRAIN_AUTOTILE_CHECK base_cells=460 grass_sand_edges=23 sand_water_edges=23 grass_water_edges=23 used_cells=529 ok=true`；Validator v3 **291/291 PASS**（699 runtime files）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check`、`tools/ci.sh` 快速门禁一次 PASS（未跑 `--full`）。详细 SHA/日志/前后对照见 `EVIDENCE.md`。
- 状态：**IN_REVIEW**；D-008 仍待负责人视觉验收；D-011 已按 README 改回 IN_REVIEW；D-015/D-016 已修复待复核；不宣称视觉通过/冻结风格/批量生产。

### 9.7 M1B-R4-A 高保真村民与 Style Kit 验证快照（2026-12-22，状态 IN_REVIEW）

- 证据目录：`~/.warfire/smoke/m1b-r4a-villager-20261222/`（从零生成；`EVIDENCE.md` SHA-256 `9b218bebad8a31a86843c6e56f68c983d5d79df4891abb40b4c579e1b8fd2792`）；旧 R3-E 目录只读复用（非村民建筑/环境/地表 raw 只读复制补齐综合校验）。
- 新增/修改（仅文本）：`style_kit/__init__.py`、`textures.py`、`materials.py`、`modeling.py`；`character_egypt.py`、`render_p0.py`、`build_atlases.py`、`validate_assets.py`、`test_art_pipeline.py`、`config/p0_egypt_age1.json`（schema v3；蓝队色 `#3F8CFF`；`style_kit`/`villager_geometry_contract`；13 视图契约）。
- 实测关键指标：源模型 **74,418 顶点 / 140,204 三角面 / 273 源部件 / 28 骨骼**（16 核心 + 10 手指 + 2 布料辅助；无 Voxel Remesh 最终表面）；22 材质 × 4 图（BaseColor/Roughness/Normal/AO，1024×1024，88 张，`texture_manifest.json` SHA-256 `008743dc656d5e1a73d7a42cec30e45e2cad05d99f89571e8a768c1b3a7095d0`），每材质 4 个 Image Texture 节点；body/team UV 覆盖 100%；Cycles AO 烘焙 `textures/bakes/villager_cycles_ao_1024.png`（2.0624 s）；源 `.blend` SHA-256 `f0f1e2b3f216b0c5855f0f3e1e969663c78ce47773fcbf8b69cdf8052a57386d`；UV layout SHA-256 `cf62d6b5bc969f47a63ec14bc106f4eb7888e3870e14941f5bc337761f090d48`。
- 相机/坐标：标定 `max_ground_error_px=0.000283`、`anchor_error_px=0.000257`、`max_footprint_corner_error_px=0.000254`、`height_scale_error_px=0.000040`；8 方向投影 `max_angle_error_deg=0.0`；anchor 投影 `0.000198 px`；逐帧落地穿透 `2e-06 px`；Godot `GODOT_ISO_CALIBRATION map_to_local_max_delta_px=0.000000000 roundtrip_max_cells=0.000000000000 used_cells=529 pass=true`。
- 动画：Idle 8f@8FPS / Walk 10f@10FPS / Gather 8f@8FPS / Build 8f@8FPS × 8 方向 = 272 Beauty + 272 Mask（544 张）；高度 Idle 144–155、Walk 140–156、Gather 134–160、Build 134–160 px；无裁切；局部队色 Mask 5.169%–9.589%（仅头巾带/腰封/侧垂布条/左上臂带/右腕带；皮肤/亚麻/金属/木保持原色）。
- 实际执行：`test_art_pipeline.py` → `ART_PIPELINE_SELFTEST_OK checks=passed negative_fixtures=28`；Blender calibrate（samples 24）→ pass；Blender assets `--asset villager`（samples 24）→ `villager done images=544 elapsed_s=53.90`；`atlas_builder` → `ATLAS_BUILD_OK runtime_files=703 atlases=17`；`run_godot_prototype.sh` → `GODOT_IMPORT_OK`、`GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`（`ASSET_IMPORT_LOAD_CHECK ok=true checked=29`、`DIRECTION_ANIMATION_SWITCH 64/80/64/64 ok=true`、`QUALITY_TIER_CHECK ... pass=true`、`TREE/BUILDING_SORT_KEY_POSITION_CHECK` sort-key 位置断言、`ORIENTATION_COMPASS_CHECK ok=true`、`SCALE_ZOOM_CHECK captures=3 ok=true`、`TERRAIN_AUTOTILE_CHECK base_cells=460 used_cells=529 ok=true`）；`validate_assets.py --require-godot-evidence` → `VALIDATOR_PASS checks=308 failed=0`（`runtime_files_checked=703`）。
- Previews（22 文件 = 21 PNG + 1 JSON）：`villager_views_sheet.png` 1760×1880、`villager_material_texture_board.png` 1108×2064、`villager_uv_wireframe_sheet.png` 1340×1760、`villager_game_closeup_2x.png` 900×760、`m1b_r3e_vs_r4a_comparison.png` 1640×1580（REVIEW ONLY）、`villager_{idle,walk,gather,build}_8dirs.png`、`villager_orientation_reference.png`、`preview_generation_report.json` 等；6 clean + 6 annotated Godot 4.8 真实截图（`screenshots/01,01b,02,03,04,05` 与 `annotated/02..07`）。
- 已知限制：程序化高保真样板仍非最终生产级主角质量（后续建议人工雕刻/重拓扑/手绘贴图或经批准的 Image-to-3D+人工清理）；Blender 5.3.1 对 `Material.use_nodes` 发出 Blender 6.0 移除 `DeprecationWarning`；本轮未重跑 benchmark（R3-E 基准仅参考）；未做真机/真实手指测试；`docs/烽火纪元美术与架构/images/02/media/image2.jpg` 已被负责人 47e5cd0 删除、**不再可引用/无需查看**（未重新查看）；该删除造成的 21 处失效 `<img>` 引用已按负责人清理决定在 GOV-003 移除（只读 A/B 文档仅处理失效配图引用、未改正文规则），`check_docs_links.py` 已通过；`mvnw.cmd` 存在 CRLF 检出哈希约定差异（按 blob 字节核对通过）。
- 状态：**IN_REVIEW/REWORK**；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8）；不宣称 P0 视觉通过、不冻结风格、不批量生产、不进入 P1；未改 `game/**`/内容包/Schema/协议/地图/A-B-C/P00–P15/ADR/UNSET/`art_assets/**`/`temperate_v1`；未配 LFS；未跑 `--full`。

## 10. 双通道实时预览（DUAL-MCP-01 Phase 0，IN_REVIEW）

- **架构**：`CLI + bpy + BMesh/Geometry Nodes` 为权威生产主线；`Blender GUI + Live Preview Bridge + rust-blender-mcp 0.6.0` 仅作实时预览/观察/真实雕刻与视觉反馈；MCP 不替代 CLI 生产、不得成为构建/发布强制依赖；GUI 中任何雕刻必须回写为可复现脚本/构建流程。
- **模块**（`tools/art_pipeline/live_preview/`）：`preview_bridge.py`（CLI 原子版快照：tmp→rename、版本/SHA-256/bytes、`keep` 保留最近 N 版、不覆盖权威源）、`gui_listener.py`（GUI 0.75s 低频只读轮询，校验/拒绝半写/坏 SHA/过期/重复，追加到 `PREVIEW_SCENE` 并清理旧对象）、`gui_preview_session.py`（GUI 启动入口：可选 `--sculpt-first-pass` + listener）、`sculpt_replay.py`（GUI Sculpt 笔触录制/重放；支持无 MCP 的 fresh-GUI 重放，输出顶点 digest/bbox/位移统计）。详见 [live_preview/README.md](live_preview/README.md)。
- **安全边界**：`rust-blender-mcp` 隔离安装（`~/.warfire/env/`，不写全局配置/PATH/npm）、固定版本 0.6.0、仅 `127.0.0.1:19876`（或 Unix socket）、默认 `guarded`、禁用 `--exec full`、用完卸载；guarded `exec` 实测禁止 `sys/pathlib/open/__import__/bpy.app.timers/driver_namespace`，因此 GUI 预览监听由本地启动命令（`gui_preview_session.py`）安装，MCP 以 guarded 模式附着观察（`scene`/`look`/`exec` 只读优先）。
- **Phase 0 实测**（证据 `~/.warfire/smoke/dual-mcp-mvp-20261223/EVIDENCE.md`、`ROUTE_GATE.md`；状态 IN_REVIEW，待 OpenCode/项目负责人独立复核）：可见 GUI + MCP 附着/重连；bridge v1→v2 自动刷新/坏快照拒绝/重复不重载/keep=4/GUI 重启恢复/轮询 1.371 次/秒；GUI Sculpt 3 笔触 → 全新 GUI 无 MCP 重放 8,066 顶点 digest 完全一致（0 差异顶点、最大坐标差 0.0）、CLI headless 加载/渲染/另存一致；GUI/MCP 杀死后 CLI 独立完成构建+渲染；清理无残留。**Phase 0 独立复核通过前 R4-B1/B2（人体 Clay sculpt 试点）保持 PLANNED、不启动**。
