# P0 美术资产生产任务书：128×64 埃及地形样张

> 状态：**P0 PROVISIONAL**；仅地表视觉/拼接样张，不构成正式逻辑地形、倍率、阻挡或地图内容。

## 01 基础信息
- 资产 ID（草稿）：`p0.terrain.egypt_age1_samples`
- 名称：沙地、草地、浅水及沙地—草地/沙地—水岸过渡样本
- 类别：地表 Tile 样张；环境：古埃及沙漠—尼罗河绿洲
- 版本：P0 draft 2026-12-21
- 对应：ADR-0020、C v1.2 §06/§15–§18/§20、A v1.5 §10/§11/§14、P00/P09/P10/P13/P15。

## 02 视觉设计
- 视觉候选与配色：
  - 沙地：暖米黄/金砂/浅褐程序化颗粒（3 个噪声偏移变体 `sand_00..02`）。
  - 草地：橄榄绿/草黄绿/干草色斑驳（3 个变体 `grass_00..02`）。
  - 浅水：青绿/浅绿松石水色与细波纹（2 个变体 `shallow_water_00..01`）。
  - 沙地—草地过渡：一侧草绿自然羽化到另一侧暖沙，边界带噪声不规则起伏。
  - 沙地—水岸过渡：暖沙 → 深湿岸/橄榄湿带 → 青绿水色的多段柔和过渡。
- 风格：与建筑/角色相同的手绘轻写实卡通程序化材质与统一色彩管理；无外部贴图/照片。
- 过渡方向约定（P0 拼接）：`sand_grass_transition` 中低 j 侧为草、高 j 侧为沙；`sand_water_transition` 中低 j 侧为沙、高 j 侧为水，用于 TileMapLayer 连续带状拼接验证。

## 03 建模要求
- 每个基础样本是一块 1×1 世界单位的水平正方形平面，在 Orthographic 45°/30° 标准相机下投影为 2:1 菱形；不建高低地几何。
- 逻辑地形类型/倍率/阻挡/通行/隐蔽/资源生态：**UNSET**；沙地 90% 等任何规则不烘焙进纹理，不修改正式地图/内容包。
- 资产组织：10 张 128×64 RGBA PNG 样张 + 横向 `terrain_atlas.png`（10×128×64）供 Godot `TileSetAtlasSource` 原型读取。

## 04 动画要求
- P0 静态地表样张；水波动画、道路、桥梁、八邻域自动铺砖完整连接组合不在本轮批量范围，后续按 C v1.2 规格补充。

## 05 渲染要求
- 标准 Orthographic Yaw 45° / Elevation 30°，`tile_width=128`、`tile_height=64`，约 90.509668 px/世界单位；AgX / Medium High Contrast；透明菱形外部。
- 输出：`sand_00/01/02`、`grass_00/01/02`、`shallow_water_00/01`、`sand_grass_transition`、`sand_water_transition`、`terrain_atlas.png`、样张与拼接预览图。

## 06 交付要求
- `.blend`（样张材质源）、10 张原始/运行时 PNG、Atlas 草案、Manifest/哈希、`terrain_tile_samples.png` 与 Godot TileMapLayer 运行拼接截图。
- Validator 检查 128×64、RGBA、透明角、中心不透明、纹理差异、过渡左右对比度、Atlas 尺寸/哈希，以及 Godot TileMapLayer 与 `WarfireMapProjection` 的零偏差映射。

## 07 约束
- 不改缩放/小地图/网络/内容包 0.2.1/Catalog Hash/`simulation_version`；不建立新地图 Schema 或正式资源。
- 不出现农田、木材/石材经济、第三资源、地形高低/悬崖、船只/海战等停用系统。
- 未获负责人实际 Godot 画面确认前不冻结最终美术风格、不批量生产全部时代/生态。

## 08 验收状态
- 技术原型：10 张 128×64 样张、地形成交 Atlas、预览与 Godot TileMapLayer 拼接/映射零偏差检查已完成（以实际报告/截图为准）。
- 视觉/负责人验收：**待项目负责人确认实际 Godot 画面**；逻辑地形/倍率/自动铺砖完整集未冻结、未批量生产。
