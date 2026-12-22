# M1B-R3 提示词 / 规范合规清单（M1B-R3-A 村民 + 八方向修正；M1B-R3-B 城镇中心）

> 状态：**IN_REVIEW（P0 PROVISIONAL）**；覆盖 M1B-R3-A（方向修正 + 村民/工人重做）、M1B-R3-B（城镇中心按 P03/B 重做）、M1B-R3-C（地表连接瓦片 + 自然环境/资源重做）、M1B-R3-D（最终证据收口 / Godot 综合截图与 Validator v3 289 检查）与 **M1B-R3-E（地表连接自然过渡/水岸布局/城镇视图表 MISSING 修复）**；不代表 P0 视觉验收通过、风格冻结或批量生产。
> 对应决策：U-D1=A（M1B-R2 仅技术样张，视觉不通过；修正八方向并按 A/B/C、ART_DIRECTION、P00–P15 重做）。
> 证据工作目录：`~/.warfire/smoke/m1b-r3-work-20261222/`（过程工作目录）；最终全量证据目录：`~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（M1B-R3-D 全新从零生成，`EVIDENCE.md` 状态 IN_REVIEW）；更早证据目录只读保留。

## 1. 参考图来源记录（只作造型/文化/配色/材质参考，不复制/嵌入/不读取像素）

仓库 `docs/烽火纪元美术与架构/文明种类/古埃及/` 下 5 张图鉴与 `docs/烽火纪元美术与架构/images/02/media/image2.jpg` 为必读参考；`art_assets/480p/02_civilizations/egypt/` 下不存在 `egypt_villager` 参考图目录，本轮未下载新图。生成脚本不读取、不引用、不嵌入、不采样任何参考图文件。

| 仓库相对路径 | SHA-256 | 参考点（本轮） |
|---|---|---|
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明RTS设定图鉴-1.png` | `bd979b1e42eff2033061899f966b910312546b8381f2ef622c3880f3ca2f2a8a` | 古埃及四时代广度、Age I 聚落材质/配色/单位规模参考；未作为运行时输入 |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明图鉴：尼罗河王朝盛景.png` | `850013a410a3bd8e7f46b3179bbd02f871be22fee1c0206158f241132e5f5812` | 尼罗河王朝服色（亚麻白/青金石蓝/赭红/砂岩金）、宽领饰与头巾文化母题；未作为运行时输入 |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明战略游戏百科海报-1.png` | `5059c74d1231806123cdae4a2da43f41971edd6884a78360dec9affd110973e2` | Age I–IV 建筑与兵种演进、Age I 村落布局参考；未作为运行时输入 |
| `docs/烽火纪元美术与架构/文明种类/古埃及/古埃及文明策略游戏设定图鉴.png` | `dcf42316991d1da2e5e7f6068cbfbc89f18f94ea5e8a402712a546fb4807d12d` | **本轮人工打开查看**：主色方案（砂岩金/深蓝/赭红/亚麻白）、Age I 泥砖聚落与农民造型、8 方向 N/NE/E/SE/S/SW/W/NW 与 8–12 FPS 动作帧验收口径 |
| `docs/烽火纪元美术与架构/文明种类/古埃及/埃及文明战略游戏资产图景.png` | `b07ec9fe632ad59794cd995c41208b0cc2cde60a95f534fbdf0f6d0cbb23dfc4` | 文明资产图景/材质层次参考；未作为运行时输入 |
| `docs/烽火纪元美术与架构/images/02/media/image2.jpg` | `87ddf9892a856b08b7117e599507499dd3dce69340b4940bbfac4b5136b47d94` | **本轮人工打开查看**：古埃及文明图鉴（主色砂岩金/深蓝/赭红/亚麻白；Age I 聚落/建筑；8 方向与动作帧 8–12 FPS 说明；头饰/宽领/短裙文化母题） |

## 2. 规范/提示词 → 本轮实现 → 证据 → 状态

| 来源要求 | 实现方式 | 证据/文件 | 状态 |
|---|---|---|---|
| **P00 全局美术母提示词**：2.5D 半写实历史幻想、精致手绘材质、真实三维体积、文化辨识度、清晰轮廓、移动端小尺寸可辨、避免 Q 版/玩具低模 | 重做自然 A-Pose 人体比例（连续体素融合皮肤 + 16 骨骼平滑蒙皮），分层头巾/宽领/褶裥短裙/凉鞋/编篮/锄具；程序化 roughness/metallic/bump 材质区分皮肤/亚麻/金属/木/编织，减少塑料感 | `character_egypt.py`；`previews/villager_views_sheet.png`；`previews/villager_{idle,walk,gather,build}_8dirs.png`；`screenshots/01..05`（Task E 重拍最终版） | 符合（P0 样张；视觉方向仍待负责人确认，不宣称最终风格） |
| **P01 人物与步兵**：合理头颈肩胸腰髋四肢结构、自然 A-Pose、禁止圆柱/方块拼接、分层宽领饰、头巾贴合头部、短裙/缠腰布、凉鞋、工具/编篮；A-Pose 正交正/背/左/右、头/领饰细节、工具编篮、材质板、队色区、固定游戏视角 | 身体由解剖体块体素融合；A-Pose 手臂外展；头巾收紧贴合（cap/back drape/knot/lappets）；四层 usekh 宽领+珠饰；褶裥裙/侧裹/前片/蓝前板；凉鞋/腰篮/改良锄具；新增视图渲染与汇总表 | `character_egypt.py`；`render_p0.py`（`render_villager_views`）；`raw/villager_views/*.png`；`runtime/villager_views/*.png`；`previews/villager_views_sheet.png`；Manifest `assets.villager.views` | 符合（P0 PROVISIONAL；更细文化纹样/人工拓扑清洗见未完成项） |
| **P12 动作与精灵帧**：8 方向 N,NE,E,SE,S,SW,W,NW；Idle 8f @8–10 FPS、Walk 10f @10–12 FPS、Gather 8f @8–12 FPS、Build 8f @8–12 FPS；每帧主体差异、锚点稳定、无裁切/穿地 | config v2 定义四动作帧数/时长（idle 125ms/8 FPS、walk 100ms/10 FPS、gather/build 125ms/8 FPS）；四动作全 8 方向 × 逐帧渲染；provisional 事件帧元数据；Validator 检查帧数/方向/高度/无裁切/Mask | `config/p0_egypt_age1.json`；`character_egypt.py`；`validate_assets.py`；`previews/villager_*_8dirs.png`；`validator_report.json` | 符合（P0 临时节奏/帧数；最终帧率 UNSET） |
| **P13 Codex Blender 自动化生产**：Blender 后台脚本可复现、不硬编码通过、日志与证据可核 | 全部渲染/标定/视图/预览/Validator/Godot 由脚本生成；配置/日志/Manifest 可复核；方向投影由 `world_to_camera_view` 实测 | `render_p0.py`；`build_atlases.py`；`validate_assets.py`；`test_art_pipeline.py`；`logs/*.log` | 符合 |
| **P14 资产任务提示词模板**：视图清单、参考点、比例/材质/交付约束明确 | 视图契约写入 config `expected_assets.villager.views` 与 Manifest；本合规清单记录参考与未完成项 | 本文件；`config`；`p0_specs/villager/asset_spec.md` | 符合 |
| **P15 asset_spec 资产任务书**：8 小节结构、版本/边界/验收状态、待办 UNSET | 全量重写 `p0_specs/villager/asset_spec.md`（动作/视图/骨骼/阈值/未完成项） | `p0_specs/villager/asset_spec.md` | 符合（状态 IN_REVIEW/UNSET 保留） |
| **A v1.5 §09–14**：§10 相机/投影/网格、§11 渲染管线、§12 精灵帧/八方向/朝向、§13 遮挡分层、§14 LOD | 固定 Orthographic Yaw45/Elev30、128×64、90.509668 px/世界单位；方向按逻辑网格→Blender 世界→屏幕单一真源并实测投影（≤0.5°）；④动作 high/low atlas（cell 256/128、scale 1.0/2.0、linear/nearest）；遮挡仅 sort-key 位置检查（D-005 口径保持） | `config` `direction_table`/`direction_projection_tolerance_deg`；`manifest_draft.json`/`runtime_manifest.json` `direction_validation`；`validate_assets.py` | 符合（方向错误 D-007 已修复待复核） |
| **B v1.5 §3 / §3A.3 / 古埃及 §02/04/07**：全文明比例/材质/外观参数；古埃及 Age I 服饰/配色（砂岩金、深蓝、赭红、亚麻白）；队伍色局部；工人动作 | 自然人体比例（总高约 1.78 世界单位≈139–141 px，处于 128–160 参考区间）；亚麻头巾/短裙、青金石蓝/赭红/砂岩金宽领与蓝前板、凉鞋、腰篮、木柄青铜锄；队色仅头巾带/腰封/侧垂饰+尾/左上臂带/右腕带，逐帧 3%–10%；四动作 8 方向 | `character_egypt.py`；`config` `team_mask`；`validator_report.json` frame mask ranges | 符合（P0 样张；Attack/Hurt/Death 等留 BACKLOG） |
| **ART_DIRECTION / ASSET_SPECIFICATION**：半写实手绘、统一左上暖主光+右冷补光+柔背光、AgX Medium High Contrast、透明 RGBA、清晰轮廓；材质不得塑料化 | 共享相机/三点光/AgX 配置；材质 roughness/metallic/noise/bump 分层；透明 RGBA 单帧与独立软阴影；A-Pose 正交与细节视图 | `camera_rig.py`；`character_egypt.py` `create_villager_materials`；`raw/villager_views/*.png`；`previews/villager_views_sheet.png` | 符合（P0 视觉仍待负责人验收） |
| **ANIMATION_GUIDELINES**：清晰步态/动作阶段、关节过渡、帧间差异、循环锚点稳定、provisional 元数据不得反向影响权威模拟 | 16 骨骼平滑权重；Walk 10 帧含接触/通过相位；Gather/Build 低姿态循环含抬起/命中相位；脚底锚点 (128,208) 固定；provisional_event_frames 仅元数据 | `character_egypt.py` `_create_actions`；`render_p0.py`；`validate_assets.py`；`previews/villager_*_8dirs.png` | 符合（P0 PROVISIONAL；生产级动画清洗 BACKLOG） |

## 3. D-007 / D-008 修复记录

### D-007 八方向映射（本轮修复，待复核）

- 旧错误：`config` `direction_vectors` 与 `character_egypt.py` `DIRECTION_VECTORS` 将 N 定义为 Blender `+Y`，整组反向 180°（N 显示正面、S 显示背面、E/W 对调）。
- 修复：config schema 升级 `m1b-p0-egypt-age1-config-v2`，以 `direction_table` 记录每方向 `grid_vector` / `blender_world_vector` / `screen_unit_vector`；删除 `character_egypt.py` 重复常量，统一 `load_direction_table` 读取 config；`Manifest`/`README`/`Validator`/负向夹具同步。
- 实测：`render_p0.py` 在真实正交 Yaw45/Elev30 相机下用 `world_to_camera_view` 投影 rig 本地 `+Y` 前向，8 方向最大夹角误差 `0.0°`（容差 `0.5°`），写入 `manifest_draft.json`/`runtime_manifest.json` `direction_validation`；`previews/villager_orientation_reference.png` 显示逻辑 i/j 轴、屏幕指南针、8 方向箭头、方向表与 N..NW 实际渲染帧（N 背面、S 正面、E 右侧、W 左侧）。
- 负向夹具：旧方向表（N=(0,1)）与 180° 错表投影验证均使 Validator 非零失败。

### D-008 P0 模型未按文档/提示词构造（本轮仅关闭村民部分，整体仍 OPEN）

- 本轮已处理（村民）：A-Pose 基模与手臂外展；头巾收紧贴合、腋下无粗环；四层宽领饰；褶裥短裙/侧裹/前片；凉鞋/编篮/锄具；四动作 Idle8/Walk10/Gather8/Build8 全 8 方向；P01 全部视图；高低图集与真实 Godot 高/低档加载；Mask 3–10%；静态守卫与负向夹具。
- M1B-R3-B/C/D 已处理：城镇中心去展示底座/5×5 视觉 footprint/全部 P03 视图；地表 512 无缝母版/96 连接瓦片与 Godot 自动连接；棕榈 2 变体与灌木/岩石/浆果/金矿重做 + 4 视图；Godot 07 方向指南针/近标准远三档缩放/6 clean + 6 annotated 截图与最终全量证据目录 `m1b-r3-egypt-art-20261222/`。
- 明确 BACKLOG：Attack/Hurt/Death 正式动作全集、生产级拓扑/UV/权重清洗、最终帧率冻结、建筑三态/升级、20 文明/四时代、完整 4–8 植物变体、道路/桥梁/沼泽等非 P0 内容、正式内容包/Schema/地图/产品接入。

## 4. 未完成 / UNSET / 限制

- 视觉/风格验收：**待项目负责人**查看实际渲染与 Godot 原型画面后决定；本清单不构成视觉通过。
- 逻辑占地/碰撞/资源/刷新/地形倍率：UNSET；P0 仅视觉与图集验证。
- 最终帧数/FPS、正式 ID、Attack/Hurt/Death、建筑多态：UNSET 或 BACKLOG。
- 本轮只提交文本脚本/配置/规格/文档；`.blend`、原始帧、Atlas、视图与截图仅存本机 smoke 目录，不入 Git；不提交任何二进制。
- 参考图仅作文化/配色/造型参考，生成脚本不读取/嵌入参考图；`art_assets/**` 未修改，未配置 LFS（U-D2 DEFERRED）。


## 5. M1B-R3-B 城镇中心合规对照（P03 / B §3.2 / §3A.6 / 古埃及 §02/04/07）

| 来源要求 | 本轮实现 | 证据 | 状态 |
|---|---|---|---|
| **P00**：半写实历史幻想、精致手绘材质、文化辨识度、清晰轮廓 | 收分泥砖围墙/角楼/墙垛、中央门楼与深门洞木门台阶、退台主厅/上层屋顶室、棕榈木梁门廊、蓝/绿松石/赭红条纹遮阳棚与垂幔、蓝布门旗、院落陶罐/编篮/亚麻袋/木箱；程序化 noise/roughness/metallic 区分泥砖/灰泥/木/布/陶/金属 | `assets_egypt.py` `create_town_center`/`create_town_center_materials`；`previews/town_center_views_sheet.png`；`previews/town_center_breakdown.png`；`previews/town_center_materials.png` | 符合（P0 样张；视觉方向仍待负责人确认） |
| **P03 建筑城墙城门**：Age I 泥砖行政院/院落、棕榈木梁、蓝布门旗；去除展示底座/后期时代符号；P03 全视图（game 45/30、front/back/left/right 正交、plan、结构拆分、材质细节板、队色区域） | 移除 `Plinth_Lower/Upper` 与底座镶条，改为围墙内贴地同材质 `Base_CourtyardFloor`（非展示底座）；移除 `Gate_SolarDisc/Gate_SolarRay` 太阳徽记；无方尖碑/塔门/多柱大厅/巨型神庙；生成 game/mask/shadow 768×768、front/back/left/right/plan 512×512、breakdown 1920×1360（6 组 640×640：walls/gate/main_hall/roof_beams/awning/props）、materials 768×512、team_mask_regions 1024×512 与 3 张 previews | `render_p0.py` `run_town_center`；`atlas_builder/build_atlases.py` town preview functions；`config` `expected_assets.town_center.views`/`breakdown_groups`/`preview_sheets`；Manifest `assets.town_center` | 符合（IN_REVIEW） |
| **P14/P15**：任务书/视图/参考来源/未完成项清晰 | 重写 `p0_specs/town_center/asset_spec.md`；记录参考路径/SHA/参考点；`front_axis=local_+Y`、逻辑 footprint UNSET、5×5 视觉 footprint 基线、静态单态 normal、三态/升级/动画 BACKLOG | `p0_specs/town_center/asset_spec.md`；`~/.warfire/smoke/m1b-r3-work-20261222/EVIDENCE_M1B-R3-B.md` | 符合（IN_REVIEW） |
| **B v1.5 §3.2 / §3A.6**：城镇中心 5×5 推荐基线；逻辑占地 UNSET；Age I 建筑组件与材质 | 归一化接地后按 XY 1.60 / Z 1.62 缩放为 5×5 视觉 footprint 基线（640×320 px 菱形），画布 768×768、锚点 (384,560)；sprite alpha bbox 在 5×5 菱形范围内；`visual_footprint_cells=[5,5]`、`visual_footprint_status=PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA`、`logical_footprint=UNSET`；`front_axis=local_+Y` | `config`；Manifest；`validate_assets.py` town metadata/footprint checks；`previews/town_center_views_sheet.png` | 符合（不写入地图/寻路/内容包/Definition） |
| **B 古埃及 §02/04/07 + ART_DIRECTION / ASSET_SPECIFICATION**：砂岩金/深蓝/赭红/亚麻白；Age I 泥砖聚落；统一暖左上主光/冷补光/柔背光、AgX、透明 RGBA；半写实手绘 | 泥砖/灰泥/夯土/棕榈木/青金石蓝/绿松石/赭红/砂岩金/米白/陶/编织/亚麻材质；三点光 AgX；独立径向软接触阴影 `town_center_shadow.png`（主 sprite 不含阴影）；主 sprite/阴影/对照视图/材质板均为同一模型材质 | `assets_egypt.py`；`camera_rig.py`；`raw/buildings/egypt/age_01/town_center/*`；`runtime/buildings/egypt/age_01/town_center/*` | 符合（视觉待负责人验收） |
| Team Color Mask：仅门楼两条垂旗，阈值 0.002–0.05，整栋不得染色 | 仅 `Team_GateBanner_0/1` 为队色网格；Mask 实测 **1.42%**（2557/179973 opaque 像素），在 0.002–0.05 内；Validator 检查阈值与 768×768 mask PNG/哈希；`team_mask_regions` 1024×512 示意 | `runtime_manifest.json` `assets.town_center.mask`/`views.team_mask_regions`；`validator_report.json` `town_center_local_team_mask` | 符合 |
| 游戏内表现/遮挡：Godot 4.8 原型前后遮挡检查与 5×5 visual overlay；不冒充像素级遮挡自动断言 | `main.gd` `_add_town_center` 使用独立 `town_center_shadow.png`；`03` 仅 sort-key 位置检查并更新 5×5 文案；`06` gold 菱形改 5×5 视觉占位（逻辑 UNSET）；标准场景因 5×5 建筑增大调整摆放，截图不裁切 | `godot_prototype/main.gd`；`screenshots/01,01b,02,03,04,05`；`annotated/02,03,04,05,06`；`logs/godot_prototype_engine.log` | 符合（最终截图重拍/07 指南针/三档缩放留任务 E） |
| 校验与负向夹具：新画布/锚点/5×5 footprint 字段、P03 视图与预览引用、Mask 范围；缺视图/旧 canvas/缺 mask/错误 footprint 必须失败 | `validate_assets.py` v3 新增 town metadata/sprite footprint bounds/mask PNG/shadow/8 views/breakdown groups/preview sheets 检查；`test_art_pipeline.py` 增加 4 个城镇负向夹具（总 14 个）与静态守卫（禁太阳徽记/展示底座、必须 5×5/新视图契约） | `validate_assets.py`；`test_art_pipeline.py`；`logs/test_art_pipeline.log`；`logs/validator.log` | 符合（Validator 169/169；待复核） |
| 未完成/BACKLOG：建筑三态、升级外观、建筑动画、生产级拓扑/UV、正式遮挡分层 | 本轮仅静态单态 normal；上述全部列 BACKLOG，不假称完成 | 本清单；`p0_specs/town_center/asset_spec.md`；`docs/management/TASK_BOARD.md` BL-001 | BACKLOG/未完成 |

M1B-R3-B 关键实测：模型总高 `3.6855` 世界单位；主 sprite alpha bbox `(94, 207, 674, 704)`（宽 580、高 497 px，位于 5×5 菱形范围）；Mask `1.42%`（2557/179973）；`shadow` 独立 768×768 半透明；`runtime_files=589`、`atlases=17`；Validator v3 `169/169`；`test_art_pipeline.py` `negative_fixtures=14`；Godot `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`、`DIRECTION_ANIMATION_SWITCH` 64/80/64/64、`QUALITY_TIER_CHECK pass=true`；`tools/ci.sh` 留任务 E 最终一次。


## 6. M1B-R3-C 地表与自然/资源合规对照（P06–P11 / C v1.2 §05/§15–22 / MAP_ART_GUIDELINES）

| 来源要求 | 本轮实现 | 证据 | 状态 |
|---|---|---|---|
| **P09/P10/C §15–18/§22/MAP_ART_GUIDELINES**：先做正俯视无缝基础纹理（256–512px，自然色差/颗粒/低频变化），再按统一 2:1 工具转换为 128×64 等轴测瓦片，保持 128×64 与横向 strip 扩展列/清单 | `terrain_builder/build_terrain_tiles.py` 生成 sand/grass/shallow_water **512×512** 周期正弦场母版（四边无缝，seam 指标≈内部相邻像素差）；统一菱形采样工具按 4×4 宏单元生成 48 张基础变体（每地形 16 个）128×64 RGBA；地形图集单行 **96 格 = 12288×64** | `raw/terrain_topdown/*.png`；`runtime/terrain_topdown/*.png`；`raw/terrain/*.png`；`runtime/atlases/terrain_atlas.png`；`previews/terrain_topdown_masters.png`；`previews/terrain_tile_samples.png`；Manifest `terrain.topdown_masters/tile_order/base_tiles` | 符合（IN_REVIEW） |
| **连接瓦片**：sand↔grass、sand↔water、grass↔water 的直边/外角/内角/T 形/十字连接瓦片 + 三地形交汇样张，程序化连续遮罩、不硬边描线 | 3 对有序地形（grass_sand / sand_water / grass_water）各 15 张 mask 01–15（共 45 张）：单侧叠加、边界 100% 叠加高优先级地形并匹配邻居纯色瓦片、向内连续波浪衰减（width 0.24）；mask 形状分类：straight_edge 1 bit、outer_corner 2 相邻、inner_corner 2 对边、t_junction 3 bits、cross 4 bits；另生成 `triple_junction_sand_grass_water` 三扇区连续混合瓦片；保留 2 张旧左右过渡样张 | `terrain_builder/build_terrain_tiles.py`；`config.expected_assets.terrain.connection_pairs/connection_shapes/triple_junction_tile`；`previews/terrain_triple_junction_sample.png`；`previews/terrain_mosaic_check.png`；Validator `terrain_connection_contract/coverage/edge_semantics/triple_junction_tile` | 符合（IN_REVIEW） |
| **Godot 实际拼接**：TileMapLayer/TileSet 自动连接映射；1280×720、960×540 与 21×21 大面积无格线/棋盘/菱形边框 | `main.gd` `_terrain_type(i,j)`（对角线水带 + 水塘/沙带/草地，优先级 grass<sand<water）+ `_terrain_tile_name(i,j)` 四邻边 bitmask（bit0=(i-1,j)、bit1=(i,j-1)、bit2=(i+1,j)、bit3=(i,j+1)）选择基础宏变体/连接瓦片；`_build_tilemap` set_cell 96 格图集并输出 `TERRAIN_AUTOTILE_CHECK`（base 469 / grass_sand 23 / sand_water 21 / grass_water 16 / used 529 / ok=true）；21×21 `terrain_mosaic_check.png` 使用同规则 | `godot_prototype/main.gd`；`logs/godot_prototype_engine.log`；`screenshots/01_standard_1280x720.png`、`01b_standard_960x540.png`；`annotated/06_grid_calibration_annotated_1280x720.png`；`previews/terrain_mosaic_check.png` | 符合（IN_REVIEW） |
| **P06 棕榈**：树干节纹/材质、叶片弯曲层叠/叶脉、trunk/canopy/shadow/full 同锚点、至少 2 个轻微外观变体、正/侧/顶/材质细节 | 14 段弯曲树干 + 13 道凸起叶痕环 + 冠部叶鞘/根盘；21 片三圈羽叶（V 折面/中肋/锯齿叶缘/扭转）+ 4 串椰枣；`variant_a`/`variant_b` 轻微差异（倾角/高度/叶序/日期），同锚点 (192,392) 同画布 384×448；四视图 384×384 + 材质板 | `assets_egypt.py` `create_palm_tree(variant)`；Manifest `palm_tree.variants/views`；`previews/environment_views_sheet.png`；Validator `palm_tree_variants/layers_no_crop/environment_views_palm_tree` | 符合（4–8 全变体 BACKLOG） |
| **P07/P08/P11 灌木/岩石/浆果/金矿**：自然叶形枝条/自然岩石风化/浆果食物可读/金矿暗岩+石英+金块区别于岩石；不出现木材/石材符号；保持 256×256/(128,192)、独立软阴影、无裁切 | 灌木：9 主茎+27 侧枝+约 108 片扁平叶簇+干穗；岩石：6 主岩块（subdivisions 2–3）+7 碎石+四色风化砂岩；浆果：26 叶簇+4 核心+56 颗红/橙/紫红浆果（半径 0.062）+成对果；金矿：7 暗岩/赭岩块 + 4 石英脉/2 石英块 + 14 金块（metallic 0.80/emission 0.16）+4 金脉板；各返回共享材质 palette 渲染材质细节板；阴影均独立 | `assets_egypt.py`；Manifest 各资产 `views/sprite/shadow/palette`；`previews/environment_views_sheet.png`；Validator `*_sprite/*_shadow_separate/environment_views_*` | 符合（IN_REVIEW） |
| **校验/负向夹具**：瓦片覆盖/连接类型/连续性、props 视图/锚点/阴影；缺连接瓦片/缺 props 视图必须失败；既有检查不减/不放宽 | Validator v3 新增 `terrain_connection_contract`（3 对×15 mask、5 类形状、16 宏变体、triple）、`terrain_connection_coverage`、`terrain_topdown_masters`（512×512+哈希+seam 指标）、`terrain_connection_edge_semantics`（逐 mask 比对 center/overlay 母版均值）、`terrain_triple_junction_tile`、`palm_tree_variants`、`environment_views_*`/`environment_view_*`（5 资产×4 视图）；`test_art_pipeline.py` 新增 `missing_connection_tile`、`missing_env_view`（总 16 个负向夹具）与静态守卫（96 格地形/连接契约/视图契约/terrain_builder 调用/Godot autotile 文案） | `asset_validator/validate_assets.py`；`test_art_pipeline.py`；`logs/validator.log`；`logs/test_art_pipeline.log` | 符合（Validator 287/287；16 负向夹具；待复核） |
| 未完成/BACKLOG：道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、4–8 全棕榈变体、灌木/岩石/资源变体与耗尽状态、动态地表、逻辑地形映射 | 本轮仅 3 地形基础+连接瓦片、2 棕榈变体、各 1 套静态环境/资源样张；其余均列 BACKLOG；逻辑地形映射/资源/占地 UNSET | 本清单；6 份 `p0_specs/*/asset_spec.md`；`docs/management/TASK_BOARD.md` | BACKLOG/未完成 |

M1B-R3-C 关键实测：地表面板 3×512×512 母版（seam 指标见 `logs/terrain_assets.log`）；96 张 128×64 瓦片（48 基础变体 + 2 旧过渡 + 45 连接 + 1 三地形交汇）；地形图集 12288×64；Godot `TERRAIN_AUTOTILE_CHECK base_cells=469 grass_sand_edges=23 sand_water_edges=21 grass_water_edges=16 used_cells=529 ok=true`；环境/资源 5 资产共 20 张 384×384 视图；棕榈 2 变体；`runtime_files=699`、`atlases=17`；Validator v3 `287/287`；`test_art_pipeline.py` `negative_fixtures=16`；`tools/ci.sh` 留任务 E 最终一次。


## 7. M1B-R3-D 最终收口（全新最终证据目录）

- 最终证据目录：`~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（从零全量生成；`EVIDENCE.md` 状态 **IN_REVIEW**）；工作目录 `~/.warfire/smoke/m1b-r3-work-20261222/` 与更早证据目录只读保留，不覆盖。
- 最终 Godot 4.8 真实运行：6 张 clean（`screenshots/01,01b,02,03,04,05`）+ 6 张 annotated（`annotated/02,03,04,05,06,07_orientation_compass_annotated_1280x720.png`）；`06` 为 5×5 金色视觉占位（逻辑 UNSET）；`07` 网格 i/j 轴 + 屏幕指南针（N 上/E 右）+ 8 方向投影箭头 + 8 方向实际帧（N 背面/S 正面/E 右侧/W 左侧）；`SCALE_ZOOM_CHECK near=1.50 standard=1.00 far=0.65 captures=3 ok=true`；`ORIENTATION_COMPASS_CHECK ... ok=true`；`TERRAIN_AUTOTILE_CHECK base_cells=469 grass_sand_edges=23 sand_water_edges=21 grass_water_edges=16 used_cells=529 ok=true`；`GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`。
- 预览：`previews/` 生成全部要求项（asset_contact_sheet、villager_idle/walk/gather/build_8dirs、villager_views_sheet、villager_orientation_reference、town_center_views_sheet/breakdown/materials、environment_views_sheet、terrain_topdown_masters/tile_samples/mosaic_check/triple_junction_sample、scale_zoom_check（近/标准/远三档 Godot 捕获合成）、m1b_r2_vs_m1b_r3_comparison（图内标 REVIEW ONLY - NOT RUNTIME ASSET，不写入 runtime_manifest.json））。
- 校验：Validator v3 **289/289**（`runtime_files_checked=699`，逐一校验干净/标注分组、07 指南针、05 下半区队色像素、方向三向量与投影、四动作、城镇中心 5×5 视觉 footprint 与 8 视图/预览、地形 96 瓦片连接/母版/边缘语义、5 资产环境视图/棕榈变体、QUALITY_TIER_CHECK/sort-key/autotile/orientation/zoom 日志标记与 previews 清单及 comparison 未被 runtime_manifest 引用）；`test_art_pipeline.py` `negative_fixtures=17`（新增 `missing_annotated_07`）；`tools/ci.sh` 快速门禁仅运行一次（日志 `logs/ci_quick.log`，未运行 `--full`）。
- 边界：仅文本改动，未改 `game/**`、内容包、Schema/协议、地图、A/B/C、P00–P15、ADR/UNSET、`art_assets/**`、`temperate_v1`；未配 LFS/未提交二进制/未装全局软件/未上传素材；未冻结风格、未批量生产、未宣称 P0 视觉验收通过；建筑三态、Attack/Hurt/Death、4–8 全棕榈变体、道路桥水岸等 BACKLOG；旧 M1B 二进制证据已被覆盖丢失（仅剩 3 份 EVIDENCE 文本快照，如实披露）。

## 8. M1B-R3-E 修复合规对照（地表自然过渡 / 水岸避让 / 视图表 MISSING）

| 复核问题 | 修复方案（实际执行） | 证据 | 状态 |
|---|---|---|---|
| **D-015 P1**：连接瓦片边界硬阶梯/硬三角拼块，水塘压入 5×5 城镇中心右下/入口与角色脚下；Validator 无平滑度检查 | `terrain_builder/build_terrain_tiles.py` 连接权重改为 0.52 格宽 `connection_overlay_weight` + 周期 tangential 波（masked edge=1/far edge=0，同 mask 相邻周期连续；legacy/triple 同步平滑）；`main.gd`/`atlas_builder` `_terrain_type` 改轴对齐对角带（`j<=-6` 右上水带、`j=-5..-3` 沙岸、`j=-2..8` 草地、`j>=9` 左下浅水），移除旧斜线水带/圆形水塘；城镇中心、5×5 视觉 footprint、全部展示角色/道具位于 dry grass/sand；Validator 新增 `terrain_connection_smoothness`（软过渡面积≥0.18、最大梯度≤0.34、masked edge≥0.80、对边剖面差≤0.065）+ `hard_step_connection_tile` 负向夹具 | `terrain_builder/build_terrain_tiles.py`；`godot_prototype/main.gd`；`atlas_builder/build_atlases.py`；`asset_validator/validate_assets.py`；`test_art_pipeline.py`；`~/.warfire/smoke/m1b-r3e-egypt-art-20261222/previews/terrain_mosaic_check.png`、`screenshots/01/01b/03`、`annotated/06`、`previews/scale_zoom_check.png`、`validator_report.json` | 符合（IN_REVIEW，待负责人视觉复核） |
| **D-016 P2**：`town_center_views_sheet.png` 显示 `MISSING: previews/town_center_breakdown.png` | `build_atlases.py` 先生成并 `shutil.copy2` breakdown 预览，再生成 views sheet；sheet 的 breakdown 面板改读 runtime breakdown entry；新增 `previews/preview_generation_report.json`（missing/missing_panels/breakdown_source/required_previews_present）；Validator 新增 `preview_generation_report` + `stale_preview_report` 负向夹具 + 静态顺序 guard；重生成后 6 组拆分完整可见、无 MISSING | `build_atlases.py`；`~/.warfire/smoke/m1b-r3e-egypt-art-20261222/previews/town_center_views_sheet.png`、`preview_generation_report.json`；`test_art_pipeline.py`；`validator_report.json` | 符合（IN_REVIEW，待复核） |
| **台账一致性**：TASK_BOARD/PROJECT_LOG 旧占位状态、EVIDENCE 旧 BLD-CAP-03 状态、D-011 误写 CLOSED | `TASK_BOARD.md` 更新已推送任务真实 commit SHA 与状态；`PROJECT_LOG.md` 更新提交 SHA 并清除过期占位；`~/.warfire/smoke/m1-blender-capability-20261222/EVIDENCE.md` 指向 `EVIDENCE_BLD-CAP-03.md`；`DEFECT_REGISTER.md` 将 D-011 改回 IN_REVIEW（待复核方/负责人确认），新增 D-015/D-016（IN_REVIEW 待复核），D-008 保持 IN_REVIEW；`REVIEW_LOG.md` 记录状态纠正说明 | `docs/management/TASK_BOARD.md`、`docs/PROJECT_LOG.md`、`docs/management/DEFECT_REGISTER.md`、`docs/management/REVIEW_LOG.md`、`~/.warfire/smoke/m1-blender-capability-20261222/EVIDENCE.md` | 符合（IN_REVIEW） |
| 全新最终证据目录与校验 | 从零生成 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`：`test_art_pipeline.py`（`negative_fixtures=19`）→ calibrate 24 → assets 20 全量 → benchmark 32（Eevee 0.7545s / Cycles Metal 2.1656s）→ `atlas_builder`（`runtime_files=699 atlases=17`）→ `run_godot_prototype.sh`（`GODOT_PROTOTYPE_OK clean=6 annotated=6 failures=0`、`TERRAIN_AUTOTILE_CHECK base_cells=460 grass_sand_edges=23 sand_water_edges=23 grass_water_edges=23 used_cells=529 ok=true`）→ Validator v3 **291/291 PASS** → verify_sha256sums / check_docs_links / git diff --check → `tools/ci.sh` 快速门禁仅一次 PASS（未跑 `--full`） | `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/EVIDENCE.md`、`logs/`、`validator_report.json`、`runtime_manifest.json` | 符合（IN_REVIEW） |
| 未完成/BACKLOG | 道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、4–8 全棕榈变体、环境/资源变体与耗尽态、建筑三态/升级/动画、Attack/Hurt/Death、生产级拓扑/UV、逻辑地形映射 UNSET；P0 视觉/风格仍待负责人验收；旧 M1B 二进制证据丢失（D-010 ACCEPTED）不追 | 本清单；`docs/management/TASK_BOARD.md`、`DEFECT_REGISTER.md` | BACKLOG/未决 |
