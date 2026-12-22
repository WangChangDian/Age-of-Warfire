# P0 美术资产生产任务书：古埃及 Age I 地表样张与连接瓦片

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 对应轮次：M1B-R3-C（按 P06–P11 / C v1.2 / MAP_ART_GUIDELINES / ART_DIRECTION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.terrain.egypt_age1_samples`
- 中文名：古埃及 Age I 地表基础材质与自动连接瓦片样张（sand / grass / shallow water）
- 类别：terrain_tiles；文明：古埃及（通用自然地表，P0 样张）；时代：Age I
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R3-C 重做：无缝正俯视母版→2:1 等轴测瓦片 + 45 张连接瓦片 + 三地形交汇 + Godot 自动连接映射；2026-12-22 M1B-R3-E 修复：0.52 格宽连续权重+周期 tangential 波平滑边界、轴对齐对角水/沙/草带、移除压迫城镇中心水塘）
- 对应章节：C v1.2 §05/§15–18/§22、P09/P10/P14/P15、A v1.5 §10–14、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION、B 古埃及 §02。
- 参考方式：以文本规范 + 古埃及图鉴配色参考（见 PROMPT_COMPLIANCE_M1B-R3.md §1）迭代；无专属地表参考图；生成脚本不读取/嵌入任何参考图；全部输出为项目原创程序化几何/材质/像素场。

## 02 视觉设计
- 先制作正俯视 **512×512 无缝基础纹理（母版）**：`sand`（暖沙色差/颗粒/低频起伏）、`grass`（橄榄草丛/干草斑块/草叶条纹）、`shallow_water`（青绿波纹/高光/低频水深变化）；采用整数频率周期正弦场 + 颗粒/斑点叠加，四边环绕无缝（seam 差 ≈ 相邻内部像素差）。
- 2:1 菱形转换：统一工具 `terrain_builder/build_terrain_tiles.py` 将母版按 4×4 宏单元采样生成 **128×64** 等轴测 RGBA 瓦片（每个基础地形 16 个宏变体，降低重复/棋盘感）；透明方形角、顶点完整覆盖（alpha 1.03 轻微重叠避免缝隙）、RGB 连续外扩避免暗边。
- 连接瓦片（程序化连续遮罩、非硬边描线）：`grass_sand`、`sand_water`、`grass_water` 三对有序地形各生成 mask 01–15 共 45 张；单侧叠加：边界处 100% 叠加高优先级地形并匹配邻居纯色瓦片，向中心 0.52 格宽 smoothstep 连续衰减 + 周期 tangential 波（`connection_overlay_weight`，周期 1 格使相邻同 mask 瓦片边剖面连续；远离边一侧为 0），覆盖 **直边 straight_edge（1 bit）、外角 outer_corner（2 相邻 bits）、内角/鞍形 inner_corner（2 对边 bits）、T 形 t_junction（3 bits）、十字 cross（4 bits）**；另生成三地形交汇样张瓦片 `triple_junction_sand_grass_water`（sand/grass/water 三扇区连续混合）。
- 保留两张某旧左-右过渡样张 `sand_grass_transition`、`sand_water_transition`（连续遮罩，兼容既有对比度校验）；旧 10 格清单扩展为 **96 格**（48 基础变体 + 2 旧过渡 + 45 连接 + 1 三地形交汇），地形图集仍为单行水平条带 **128×64/格，总尺寸 12288×64**（保持 128×64 基准与横向 strip 结构、扩展列/清单）。
- 地表分区（M1B-R3-E）：轴对齐对角带 `j<=-6` 右上浅水带、`j=-5..-3` 3 格沙岸、`j=-2..8` 中央草地、`j>=9` 左下浅水；无硬阶梯分类线与圆形水塘；所有展示角色/建筑/道具落在 dry grass/sand。
- 配色：沙 `#C8AA70/#D2B67A/#DCC48B` 系；草 `#73824B/#839053/#949D5D` 系 + 干草；浅水 `#477D7F/#559393/#67A5A2` 系；整体低到中饱和、移动端俯视可读、无强烈高频噪点导致闪烁。

## 03 建模要求
- 生成入口：`tools/art_pipeline/terrain_builder/build_terrain_tiles.py --render-dir <OUT> --config <config>`（由 `render_p0.py --mode assets --asset terrain` 调用）；输出 `raw/terrain_topdown/{sand,grass,shallow_water}.png`、`raw/terrain/<96 tiles>.png`；`render_p0.py` 另保存可编辑占位源 `sources/egypt_terrain_tiles.blend` 并在 Manifest 记录 3 张母版与 96 张瓦片哈希/尺寸/连接对/形状映射。
- Godot 原型 `main.gd`：`_terrain_type(i,j)` 定义轴对齐对角带（右上水带 `j<=-6`/沙岸 `j=-5..-3`/草地/左下浅水 `j>=9`；草地 < 沙 < 水 优先级，一侧叠加），`_terrain_tile_name(i,j)` 按 4 邻边 bitmask（bit0=(i-1,j)、bit1=(i,j-1)、bit2=(i+1,j)、bit3=(i,j+1)）选择基础变体或连接瓦片；`_build_tilemap` 用 TileSetAtlasSource 96 格逐格 set_cell，并输出 `TERRAIN_AUTOTILE_CHECK` 统计（三种连接边全部使用、529 cells、ok=true）。
- 无地形高低/悬崖/坡道/通行倍率修改；逻辑地形映射保持 UNSET；道路/桥梁/沼泽/完整水岸/全部主题组合与更多宏变体列 BACKLOG。

## 04 动画要求
- 地表为静态瓦片；本轮不实现水波动画/流动水体/动态岸线（BACKLOG）。三地形交汇为静态样张瓦片 + `previews/terrain_triple_junction_sample.png` 评审图。

## 05 渲染要求
- 3 张 512×512 母版 PNG（RGB）；96 张 128×64 RGBA 菱形瓦片；单行 `atlases/terrain_atlas.png` 12288×64；预览 `previews/terrain_topdown_masters.png`（母版 + 2×2 无缝平铺、三列）、`previews/terrain_tile_samples.png`（全部 96 格）、`previews/terrain_mosaic_check.png`（21×21 与 Godot 同映射拼接，无明显格线/棋盘/菱形边框）、`previews/terrain_triple_junction_sample.png`（三地形交汇）。
- Godot 标准视角 1280×720 与 960×540 截图使用新连接映射；TileMapLayer↔WarfireMapProjection 标定误差保持 0 / 529 tiles。

## 06 交付要求
- 3 张母版、96 张瓦片、地形图集、Manifest（tile_order/base_tiles/legacy_transition_tiles/connection_pairs/connection_shapes/triple_junction_tile/topdown_masters/tiles 哈希）、预览图、Validator 检查：母版 512×512 + 边缘无缝指标、瓦片透明角/中心不透明/纹理方差、连接覆盖 3 对×15 mask 与 5 类形状、连接瓦片边缘语义（masked edge 更接近 overlay 母版均值，unmasked edge/中心更接近 center 母版均值）、**`terrain_connection_smoothness`**（45 张连接瓦片软过渡面积 ≥0.18、最大局部权重梯度 ≤0.34、masked edge 权重均值 ≥0.80、平行 unmasked 边缝剖面差 ≤0.065，硬阶梯退化必失败）、三地形交汇瓦片、旧过渡对比度、图集条带尺寸 12288×64 与哈希、Godot `TERRAIN_AUTOTILE_CHECK` 标记。
- 负向夹具：缺连接瓦片（`terrain_connection_coverage`）、二值化硬阶梯连接瓦片（`terrain_connection_smoothness`）必须失败；既有检查不减少、不放宽。

## 07 约束
- 不改 `game/**`、内容包、Schema/协议、地图逻辑数据、阻挡、视野、资源点、通行倍率或正式内容包；不引入高低差/悬崖/坡道/海域/船只；不修改 `art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`；不提交二进制/不配置 LFS。

## 08 验收状态
- 技术原型：M1B-R3-C 已生成并纳入 Asset Validator v3（以最终证据目录 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/validator_report.json` 为准）；状态 **IN_REVIEW**。
- 视觉/负责人验收：待项目负责人确认实际 Godot 画面与预览；未批量生产、未冻结风格。
- 未完成/BACKLOG：道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、更多宏变体与重复抑制策略、逻辑地形映射（UNSET）。
- 最终收口（M1B-R3-E）：`~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 291/291、runtime 699 files、19 负向夹具、Godot 6 clean + 6 annotated 截图；旧 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/` 与工作目录只读保留）。
