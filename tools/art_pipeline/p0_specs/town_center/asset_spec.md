# P0 美术资产生产任务书：古埃及 Age I 城镇中心

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终建筑规格、风格冻结或批量生产。
> 本轮对应 M1B-R3-B（U-D1=A 后按 P00/P03/P14/P15、A v1.5 §10–14、B v1.5 §3.2/§3A.6/古埃及 §02/04/07、ART_DIRECTION、ASSET_SPECIFICATION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.egypt.age1.town_center`
- 中文名：古埃及 Age I 城镇中心（泥砖行政院 / 聚落核心 P0 样张）
- 类别：建筑 / 聚落核心样张；文明：古埃及；时代：Age I「尼罗聚落」
- 版本：P0 draft 2026-12-21（M1B-R2 阈值/披露同步；2026-12-22 M1B-R3-B 按 P03/B 重做、画布/锚点/5×5 视觉 footprint 与全部 P03 视图）
- 对应章节：ADR-0018/0019/0020、A v1.5 §10–14、B v1.5 §3.2/§3A.6（城镇中心 5×5 推荐基线）/古埃及 §02/04/07、P00/P03/P14/P15。
- 参考方式：只读查看 `art_assets/480p/02_civilizations/egypt/egypt_town_center_a1/references/egypt_town_center_a1_concept_game_0001.png`（SHA-256 `f18b8edce23660890625fe9f961597364a1865fe757f782dee6bfed6f9785887`）作为体量/构图/配色参考（退台泥砖基座、收分围墙与角楼、中央门楼与台阶、上层屋顶室、棕榈木梁、条纹遮阳棚、门旗与院落道具）；**不复制、不嵌入、不抠图、不采样**参考图像素，生成脚本不读取参考图；输出为原创程序化 Blender 几何/材质。其余古埃及图鉴参考见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md) §1 与 README §9.1；`art_assets/**` 未修改（U-D2 DEFERRED）。

## 02 视觉设计
- Age I 定位：**泥砖行政院/泥砖院落 + 棕榈木梁 + 蓝布门旗**。核心构件：
  - 厚实收分泥砖围墙（四周）、四角收分角楼与墙顶雉堞/墙垛、墙脚潮湿风化带、灰泥/泥砖修补片、墙顶连续蓝/米白/赭红彩绘饰带；
  - 中央门楼：厚门柱/门楣、彩绘饰带与雉堞、内凹深色门洞、木门扇/门框/木门楣、宽浅石阶与两侧矮墙；
  - 退台主厅与上层屋顶室：收分泥砖体、彩绘水平饰带、灰泥修补、狭窄通风槽与木过梁、屋顶棕榈木梁；
  - 木柱门廊 + 蓝/绿松石/赭红/亚麻白条纹遮阳棚与垂幔；
  - 门楼两侧旗杆与两条局部队伍色垂旗（蓝布门旗）；
  - 院落道具：陶罐（彩绘环带/盖）、编篮、亚麻袋、木箱等少量点景。
- 本轮移除：旧棕色/木板展示底座（`Plinth_Lower/Upper` 与底座镶条）与门楣太阳徽记/光芒（`Gate_SolarDisc/Gate_SolarRay`；属后续时代视觉，已完全去掉，不再作为 P0 候选）。**没有**方尖碑、塔门、多柱大厅或巨型神庙等后期时代符号成为主视觉。
- 台基处理：不设无关展示底座；仅在围墙内设置与建筑同材质、贴地的夯土院落地面（`Base_CourtyardFloor`），被围墙/角楼/门楼包围，不向外伸出台阶形成展示底板；建筑墙体/角楼/门楼/主厅/台阶底部接地 z=0（归一化后）；地面接触阴影为独立软阴影 sprite（`town_center_shadow.png`），不烘焙进主 sprite。
- 材质/配色：泥砖（土黄/浅泥砖/深泥砖/风化泥面）、灰泥修补（浅/中）、夯土院落、棕榈木（浅/深/深木）、青金石蓝/暗蓝、绿松石、赭红、砂岩金、米白饰带、深色门洞内壁、深木门、红陶器、编篮、亚麻袋/麻布、队色布；程序化 noise/roughness/metallic 区分泥砖颗粒、灰泥、木纹、布褶与金属，避免塑料感。
- 比例：模型总高约 **3.69 世界单位**；统一 Orthographic Yaw 45°/Elevation 30°、90.509668 px/世界单位渲染。
- 队伍色区域：**仅门楼两侧旗杆上的两条垂旗布面**为局部 Team Color Mask；建筑主体、木梁、灰泥、遮阳棚、陶罐与金属保持原色，禁止整建筑换色。阈值 **0.002–0.05**（不放宽）；本轮实测 **1.42%**（2557/179973 opaque 像素）。

## 03 建模要求
- 组件：见 §02 核心构件；按 B §3.2/§3A.6 **5×5 推荐视觉 footprint 基线**（每格 128×64，5×5 菱形宽 640 px × 高 320 px）重建比例；模型由原 3×3 内部坐标归一化接地（shift -0.19）后按 XY 1.60 / Z 1.62 缩放，塔楼/台阶/院落均落在 5×5 视觉范围（游戏 sprite alpha bbox 在 768 画布内 x 94..674、y 207..704，相对锚点 (384,560) 处于 ±320/±160 菱形及留白内）。
- 源 `.blend`：`~/.warfire/smoke/m1b-r3-work-20261222/sources/egypt_town_center.blend`（工作证据目录；旧目录只读保留，旧二进制证据已覆盖，仅剩 3 份 EVIDENCE 文本快照）。
- 画布与锚点：**768×768**，地面接触锚点 **(384, 560)** px；锚点绑定建筑接地中心，不随 PNG 中心/顶部漂移；底部留白 64 px、左右/顶部均不裁切。
- 逻辑占地：**UNSET**。`visual_footprint_cells=[5,5]` 仅为 `PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA`，不写入地图、寻路、放置规则、内容包或建筑 Definition；Manifest 明确 `logical_footprint="UNSET"`、`visual_footprint_diamond_px={"width":640,"height":320}`。
- 入口/朝向：**front_axis = local_+Y**；门楼入口立面位于本地 +Y（世界 +Y = 网格 +i 方向，45° 相机下朝屏幕右下）；P03 控制视图 front 为本地 +Y 立面，back/left/right 对应其余三面，plan 为顶视；入口逻辑交互格与可达性 UNSET。

## 04 动画要求
- 本轮仍为**静态单态 normal** 建筑 P0 样张；normal/damaged/constructing 三态、时代升级外观、建造/受损动画与状态映射均在台账记为 **BACKLOG**，本轮未实现、不假称完成。
- 验收仅验证 45°/30° 游戏视角、front/back/left/right 正交立面与 plan 顶视的一致性、6 个结构拆分组与材质板。

## 05 渲染要求
- 统一 Orthographic Yaw 45° / Elevation 30°、128×64 2:1 网格比例、暖主光/冷补光/柔背光、AgX Medium High Contrast、透明 RGBA；控制视图按相机相对灯光重布光。
- 主输出（768×768）：`town_center_game.png`（建筑本体+队色布，不含阴影）、`town_center_mask.png`（仅队色 Mask 白模）、`town_center_shadow.png`（独立径向软接触阴影，alpha 0..>0 半透明）。
- P03 视图（Manifest `views`，写入 config 契约）：
  - `front_orthographic` / `back_orthographic` / `left_orthographic` / `right_orthographic` / `plan`：512×512 正交对照图；
  - `breakdown`：1920×1360 结构拆分汇总图（`previews/town_center_breakdown.png` 同图副本；6 个子系统 raw panel 各 640×640：`walls` 围墙+角楼+院落地面、`gate` 门楼+门+台阶+旗杆、`main_hall` 主厅+上层屋顶室、`roof_beams` 棕榈木屋顶梁/梁端、`awning` 门廊柱+条纹遮阳棚、`props` 院落陶罐/编篮/亚麻袋/木箱）；
  - `materials`：768×512 材质细节板（泥砖/浅泥砖/深泥砖/风化泥/灰泥修补/夯土/棕榈木/深木/蓝布/绿松石布/红陶罐/彩绘饰带；`previews/town_center_materials.png` 为带标签评审版）；
  - `team_mask_regions`：1024×512 队色区域示意（左游戏视角 Mask / 右本地 +Y 立面 Mask，仅两条门旗）。
- 其余 previews：`previews/town_center_views_sheet.png`（全部 P03 视图与说明汇总）、`previews/town_center_breakdown.png`、`previews/town_center_materials.png`；`previews/asset_contact_sheet.png` 同步更新。
- 运行时原型以地面接触点做 sort-key 位置检查（`BUILDING_SORT_KEY_POSITION_CHECK`，仅验证前后位置关系，不是像素级遮挡自动断言）；建筑前景/屋檐/屋顶分层拆分规则保持待定，遮挡观感由 annotated 截图人工目检。Godot 原型 `annotated/06` gold 菱形改为 5×5 视觉占位（逻辑 UNSET），`03` 文案同步 5×5。

## 06 交付要求
- `.blend`、游戏视角/遮罩/独立阴影 PNG、5 张正交/顶视对照图、结构拆分 6 组 raw 图 + 汇总图、材质细节板、队色区域图、视图汇总表、Manifest 草案与运行时 Manifest（`front_axis`、`views`、`preview_sheets`、5×5 视觉 footprint 字段、哈希）。
- Asset Validator v3 检查：画布/锚点/front_axis/逻辑 footprint UNSET/5×5 visual footprint 字段与 sprite 包围盒范围、主 sprite/独立阴影/队色 Mask 阈值 0.002–0.05、8 项 P03 view 清单与文件哈希、6 个拆分组、3 个 preview sheet 文件；负向夹具覆盖缺视图、旧 canvas (512×512)、缺 mask、错误 footprint (3×3) 必须失败。
- 不提交二进制/`.blend`/PNG/大图集到 Git；所有渲染只保存在工作证据目录 `~/.warfire/smoke/m1b-r3-work-20261222/`。

## 07 约束
- 不改地图逻辑数据、阻挡、视野、资源点或正式内容包；不把视觉尺寸当逻辑占地；不引入农田、木材/石材经济、第三资源、地形高低、海域/船只等停用系统；不使用后期时代主视觉或太阳徽记；不修改 `game/**`、`art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`。
- 本样张不是正式“城镇中心”数值、解锁、成本或时代外观定稿；不得据此冻结风格或批量生产。

## 08 验收状态
- 技术原型：M1B-R3-B 已产出并纳入 Asset Validator v3（以最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/validator_report.json` 为准）；状态 **IN_REVIEW**。
- 视觉/负责人验收：**待项目负责人确认实际 Godot 画面与渲染图**；未批量生产，未冻结风格。
- 未完成/BACKLOG：normal/damaged/constructing 三态、时代升级外观、建筑动画、生产级拓扑/UV 清洗、建筑前景/屋檐分层拆分与正式遮挡策略。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。

### M1B-R3-E 补充（2026-12-22，IN_REVIEW）
- 复核发现 `previews/town_center_views_sheet.png` 左下 structure breakdown 面板曾显示 `MISSING: previews/town_center_breakdown.png`；已修复 `atlas_builder/build_atlases.py` 生成顺序（copy breakdown 预览先于 views sheet）并让 sheet 从 runtime breakdown entry 读取，新增 `previews/preview_generation_report.json` 与 Validator `preview_generation_report` 检查/`stale_preview_report` 负向夹具；重生成后 6 组拆分（walls/gate/main_hall/roof_beams/awning/props）完整可见、无 MISSING。
- 最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、runtime 699 files、Godot 6 clean + 6 annotated）；旧 `m1b-r3-egypt-art-20261222/` 只读保留。
