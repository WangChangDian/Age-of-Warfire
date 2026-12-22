# P0 美术资产生产任务书：古埃及 Age I 基础村民/工人

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 当前对应 **M1B-R4-A（2026-12-22，高保真重做古埃及 Age I 村民 + 共享 Style/Modeling Kit；继承 M1B-R3-A 的八方向/四动作/视图契约）**；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)（含 M1B-R4-A 章节）；证据 `~/.warfire/smoke/m1b-r4a-villager-20261222/EVIDENCE.md`（SHA-256 `9b218bebad8a31a86843c6e56f68c983d5d79df4891abb40b4c579e1b8fd2792`，状态 IN_REVIEW/REWORK）；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8）。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.egypt.age1.villager`
- 中文名：古埃及 Age I 基础村民/工人（8 方向 Idle/Walk/Gather/Build）
- 类别：单位 / 可复用基础角色
- 文明：古埃及（P1 首个垂直切片）；时代：Age I「尼罗聚落」
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R2 阈值/披露同步；2026-12-22 M1B-R3-A 方向与模型/动作/视图重做；2026-12-22 M1B-R4-A 高保真建模/Style Kit PBR 贴图/UV/28 骨骼/13 视图升级）
- 对应章节：ADR-0018、ADR-0019、A v1.5 §9–14、B v1.5 §3/§3A.3/古埃及 §02/04/07/§13、P00/P01/P12/P13/P14/P15、ART_DIRECTION、ASSET_SPECIFICATION、ANIMATION_GUIDELINES
- 参考方式：以文本 `asset_spec` + 规范 + Blender 自产预览迭代；仓库 `art_assets/480p/02_civilizations/egypt/` 下不存在 `egypt_villager` 参考图目录，生成脚本未读取/引用/嵌入任何参考图或 AI 精灵帧；输出全部为原创程序化几何/材质。古埃及图鉴 5 张与 `art_assets/480p/02_civilizations/egypt/` 已入库参考图（只读）的路径/SHA-256/参考点见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md) §1 与 R4-A `EVIDENCE.md` §2.2；任务书所列 `docs/烽火纪元美术与架构/images/02/media/image2.jpg` 已被负责人提交 `47e5cd0`（删除过时效果图像）删除，**不再存在、不再可引用、无需查看**（R4-A 未重新查看；R3 查看记录仅作历史保留）。`art_assets/**` 永久只读（GOV-002/U-D6），参考图元数据/README/LFS 按 U-D2 暂缓；Style Kit `texture_manifest.json` 明确 `original_work=true`、`external_pixels_used=false`、`ai_generated_images_used=false`、`reference_images_sampled=false`。

## 02 视觉设计
- 风格：2.5D 半写实历史幻想、精致手绘材质、真实三维体积与文化辨识度、清晰轮廓、移动端小尺寸可辨；避免 Q 版/过大头/纯色玩具低模。
- 历史/文化候选：古王国至新王国早期聚落的原创综合造型；暖赭肤色、亚麻白头巾与褶裥短裙、青金石蓝/赭红/砂岩金分层宽领（usekh）与蓝前板、凉鞋、左髋编篮、右手木柄青铜锄；不添加王冠、重甲、魔法装备或未定义武器。
- 人体比例（M1B-R4-A）：自然 A-Pose 高保真人体（连续 loft/Subdivision Surface/Bevel/Solidify/参数化布料网格/Curve 管，**不用 Voxel Remesh 最终表面**）；清晰头/颈/肩/胸/腰/髋/上臂/前臂/手/腿/脚与肌肉关节过渡，鼻梁/鼻翼/眼白/虹膜/眼睑/眉/嘴/耳、独立手指/脚趾；`model_height_world=1.7718`（标准相机下参考投影高 **138.88 px**）；最终渲染帧实测可见高度 Idle 144–155 / Walk 140–156 / Gather 134–160 / Build 134–160 px（128–160 内；最终比例 UNSET）。
- 组件（M1B-R4-A，273 源部件，真实几何）：贴合头部的条纹亚麻头巾（帽体/后披/左右垂片/结/尾）、四层 usekh 宽领（分层贴合肩胸 + 真实珠饰/边饰）、褶裥短裙/侧裹/前垂片/蓝前饰、凉鞋（鞋底 + 脚背/踝绑带）、左髋编篮（经纬编织条/口沿/提手/亚麻布）、右手木柄青铜锄（木柄/握把/绑扎绳/金属套/青铜刃/刃口/锻造脊）。
- 材质（M1B-R4-A，22 个 Style Kit PBR 材质，实际 4 个 Image Texture 节点/材质）：`skin, skin_shadow, linen, linen_light, linen_dark, team_cloth, headcloth, lapis, lapis_dark, terracotta, sandstone_gold, gold, bronze, wood, wood_dark, leather, basket_weave, rope, eye_white, iris, eye_dark, mouth`；每材质 **BaseColor / Roughness / Normal / AO 1024×1024** 原创确定性程序贴图（`style_kit/textures.py` 生成，存 smoke 不入 Git）；Blender Principled 节点实际挂 4 个 Image Texture（BaseColor sRGB；Roughness/Normal/AO Non-Color；Normal Map；BaseColor×AO）；保留手绘式色差/粗糙度变化/边缘磨损/AO 层次，避免塑料感。
- 队伍色区域：**仅头巾带（headcloth headband）、腰封/腰带、侧前垂布条及尾、左上臂带、右腕带**为局部 Team Color Mask（贴合布料的窄局部）；禁止整人 Tint/整身换色/身体外粗环；皮肤、亚麻、金属、木材、眼部保持原色。低饱和染布效果保留布料明暗。四队色 `red #D64A44 / blue #3F8CFF / gold #D8AC3A / teal #2A9D8F`（R4-A 蓝队改为 `#3F8CFF` 加强 vs 青金石蓝底布对比）；逐帧 Mask 占 opaque 像素 **5.169%–9.589%**（阈值 3%–10% 未放宽）。
- 原创声明：全部几何、材质、动画、视图由本项目 Blender Python 程序化原创生成，不复制任何商业游戏资产、图片、字体或外部贴图。

## 03 建模要求
- 可编辑 `.blend`（M1B-R4-A）：`EgyptVillagerRig` 为 **28 骨骼** = 16 核心（root/pelvis/spine/chest/neck/head/双臂/双手/双腿/双足）+ **10 独立手指骨** + **2 布料辅助骨**（`cloth_sash`/`cloth_back`）；A-Pose 手臂外展；连续 loft + Subdivision/Bevel/Solidify/cloth-grid/Curve 工序构造，平滑躯干权重 + 手指/布料局部绑定；服饰、头巾、宽领、凉鞋、编篮、锄具为独立分层源部件（`R4A_SOURCE_PARTS` 隐藏集合，273 个源部件）；最终 body 70,594 顶点/132,580 三角面 + team 3,824 顶点/7,624 三角面 = **74,418 顶点 / 140,204 三角面**；全部最终网格带 `UVMap`（body/team coverage 1.0）。
- 队伍色部件单独保留为独立网格对象 `Villager_Team`，仅覆盖上述局部布料区域。
- 本机证据（M1B-R4-A）：源 `.blend` `~/.warfire/smoke/m1b-r4a-villager-20261222/sources/egypt_villager.blend`（SHA-256 `f0f1e2b3f216b0c5855f0f3e1e969663c78ce47773fcbf8b69cdf8052a57386d`，4,414,850 bytes，不入 Git）；UV layout `sources/villager_uv_layout.json`（SHA-256 `cf62d6b5bc969f47a63ec14bc106f4eb7888e3870e14941f5bc337761f090d48`）；贴图清单 `textures/texture_manifest.json`（SHA-256 `008743dc656d5e1a73d7a42cec30e45e2cad05d99f89571e8a768c1b3a7095d0`）；Cycles CPU AO 烘焙 `textures/bakes/villager_cycles_ao_1024.png`（1024×1024，16 samples，2.0624 s，SHA-256 `af2f468835e5067d27d7c2d8c36bb928e172780c78efac7d61d99829d6bda8b4`）。旧目录只读保留（`m1b-r3-egypt-art-20261222/`、`m1b-r3e-egypt-art-20261222/` 等）。
- 朝向单一真源：`config/p0_egypt_age1.json` `direction_table`（grid/world/screen）定义方向；`character_egypt.py` 无重复方向常量，`set_villager_direction` 以模型本地 +Y 为前向按 `blender_world_vector` 旋转；`Manifest` 记录真实正交投影校验 `direction_validation`（容差 ≤0.5°，实测 0.0°）。
  - 方向表：N grid(-1,-1) world(-1,-1) screen(0,-1)；NE (0,-1)/(-1,0)/(+0.894427,-0.447214)；E (+1,-1)/(-1,+1)/(+1,0)；SE (+1,0)/(0,+1)/(+0.894427,+0.447214)；S (+1,+1)/(+1,+1)/(0,+1)；SW (0,+1)/(+1,0)/(-0.894427,+0.447214)；W (-1,+1)/(+1,-1)/(-1,0)；NW (-1,0)/(0,-1)/(-0.894427,-0.447214)。
- 模型朝向：静止基模面向本地 +Y；N 显示背面、S 显示正面、E 面朝屏幕右、W 面朝屏幕左。
- 地面接触点/脚底锚点：世界 `(0, 0, 0)`；256×256 画布锚点 **(128, 208)** px；模型不穿地/不漂浮。
- 逻辑占地/碰撞半径/选择半径：**UNSET**；P0 几何半径仅用于选择圈技术示例，不写入权威规则。

## 04 动画要求
- 方向：N / NE / E / SE / S / SW / W / NW，共 8 方向，顺序固定。
- 动作与节奏（P0 PROVISIONAL，写入 `config.animations` 与 Manifest）：
  - **Idle**：8 帧 @ 8 FPS（125 ms/帧）循环——呼吸/重心微动/衣摆与持械臂轻摆/头部扫视。
  - **Walk**：10 帧 @ 10 FPS（100 ms/帧）循环——接触/通过相位、屈膝、摆臂、脚落地。
  - **Gather**：8 帧 @ 8 FPS（125 ms/帧）循环——俯身以锄具低位翻挖/抬起，provisional 事件帧 `dig_hit_frames=[0]`、`lift_peak_frames=[4]`。
  - **Build**：8 帧 @ 8 FPS（125 ms/帧）循环——俯身敲击/夯实施工动作，`strike_frames=[0]`、`lift_peak_frames=[4]`。
- 每帧保持脚底锚点与固定画布，不得裁切头饰/工具；8 方向 × 4 动作 = 34 帧/方向（共 272 Beauty + 272 Mask 帧）；帧间主体有差异；可见高度（opaque bbox）目标 128–160 px；脚底稳定；无穿地/漂浮；不得由表现帧决定移动、伤害、Tick。
- 事件帧元数据仅为 P0 provisional 标记，不得反向影响玩法/模拟；最终帧数/FPS、动作库拆分、Attack/Hurt/Death 等扩展动作均为 UNSET / BACKLOG。

## 05 渲染要求
- 相机：Orthographic；世界 Yaw 45°、Elevation 30°；基准 128×64 px 2:1 菱形网格；比例约 90.509668 px/世界单位。
- 灯光/色彩：统一左上暖主光、右侧冷补光、柔和背光；AgX / Medium High Contrast；透明 RGBA PNG。
- 单元画布：256×256；高画质图集 cell 256×256（display_scale=1.0，linear），低画质图集 cell 128×128（display_scale=2.0，nearest 显示验证最简 tier 机制）。
- 局部队伍色 Mask 阈值：opaque bbox 覆盖比例 **0.03–0.10**（不放宽）；M1B-R4-A 四动作全 272 帧实测 **5.169%–9.589%**（最小 `gather_S`，最大 `idle_W`；Validator 逐帧校验）。
- P01/P14/P15 交付视图（M1B-R4-A 共 **13 项**，写入 config/Manifest，位于 `runtime/villager_views/` 与 `previews/villager_views_sheet.png`）：
  - `front_orthographic`、`back_orthographic`、`left_orthographic`、`right_orthographic`（A-Pose 512×512 正交）；
  - `head_face_detail`（头部/面部 512×512）、`hand_detail`（手部握持 512×512）、`collar_detail`（四层 usekh 宽领+珠饰 512×512）；
  - `tool_basket_detail`（独立锄具+编篮 512×512）；
  - `material_palette`（共享材质库 22 材质球 512×512）；
  - `team_mask_regions`（front S / back N 队色 Mask 区域示意）；
  - `game_view_pose`（256×256 固定 Yaw45/Elev30 游戏视角 idle NE f0）；
  - `wireframe_front`、`wireframe_game`（1024×1024，隐藏 `R4A_SOURCE_PARTS` 源部件粘土+线框诊断）。
  附加预览：`previews/villager_material_texture_board.png`（22 材质×4 图 1108×2064）、`previews/villager_uv_wireframe_sheet.png`（1340×1760）、`previews/villager_game_closeup_2x.png`（900×760）、`previews/m1b_r3e_vs_r4a_comparison.png`（REVIEW ONLY）。
- 方向视觉证明：`previews/villager_orientation_reference.png`（逻辑 i/j 轴、屏幕指南针、8 方向箭头、方向表与 N..NW 实际帧）；`previews/villager_{idle,walk,gather,build}_8dirs.png` 严格按 N..NW 顺序。
- 阴影：P0 预览使用独立运行时椭圆阴影；正式阴影策略 UNSET。
- 贴图/材质/坐标审计（M1B-R4-A）：每材质 ≥4 Image Texture 节点、88 张贴图 1024×1024 + 尺寸/哈希/原创声明校验；`anchor_projection_audit max_error_px=0.000198`；`grounding_audit max_penetration_px=2e-06`；方向投影 `max_angle_error_deg=0.0`；标定 `max_ground_error_px=0.000283 / anchor_error_px=0.000257 / height_scale_error_px=0.000040`。

## 06 交付要求
- `.blend` 源文件（本机 smoke 归档，不入普通 Git）、原始 272 帧 Beauty + 272 帧局部 Mask（R4-A 实测 `villager done images=544 elapsed_s=53.90`）、四动作高/低图集（Beauty+Mask 共 16 张）、R4-A 13 项视图 + 材质贴图板/UV-wireframe/2× 近景/R3E-vs-R4A 对比预览、Manifest 草案与运行时 Manifest（含方向表/投影校验/几何与贴图审计/13 视图）、8 方向预览与视图汇总表。
- 自动化检查（`validate_assets.py` v3，`--require-godot-evidence`，R4-A **308/308 PASS**、703 runtime files）：文件存在、方向三向量与真实投影校验、四动作×8 方向×帧数完整、256×256 RGBA/Alpha、无裁切、可见高度 128–160 px、局部 Mask 3%–10%、图集尺寸/cell/scale/filter/哈希、13 视图清单与文件哈希、Godot 高/低档真实加载与队色像素、sort-key 标记；**R4-A 新增**：22 材质清单/贴图文件 1024×1024+哈希/原创声明/每材质 ≥4 Image Texture 节点、几何阈值（≥24k 顶点/≥40k 三角/≥120 源部件）、部件角色契约、28 骨骼契约、body/team UV 覆盖 ≥0.999、anchor 投影审计、逐帧落地审计、Cycles AO 烘焙、源 blend/UV layout 哈希；负向夹具 **28 个**（R3 19 个 + R4-A 9 个：缺贴图映射/缺贴图文件/0 Image Texture 节点/UV 覆盖不足/低面数/缺手指骨/缺部件角色/外部贴图声明/缺 AO 烘焙），覆盖旧方向表/180°错表/错帧数/缺动作/缺视图/缺图集/缺 mask/伪造日志。
- 静态守卫：`test_art_pipeline.py` 禁止旧方向常量/重复帧数/硬编码 `atlas_loaded=true`/硬编码 PASS。

## 07 约束
- 不新增农田、木材/石材经济、第三资源、地形高低、船只/海战等停用内容；不得由视觉推导碰撞、速度或地形特权。
- 未获负责人对实际 Godot 画面的 P0 视觉确认前，不冻结最终风格、不批量生产 20 文明/四时代、不删除 `temperate_v1` 旧回退。
- 不写入正式内容包、Catalog Hash、`simulation_version` 或网络协议；不改 `game/**`、`art_assets/**`、A/B/C、P00–P15、ADR、UNSET、正式地图/资源。

## 08 验收状态
- 技术原型：**M1B-R4-A 最终证据目录 `~/.warfire/smoke/m1b-r4a-villager-20261222/`**（Validator `308/308`、`runtime_files_checked=703`、test_art_pipeline `negative_fixtures=28`、Godot `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0`）；状态 **IN_REVIEW/REWORK**；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8）。
- 视觉/负责人验收：**待项目负责人确认实际 Godot 画面与渲染图**；不得标为正式美术验收通过或风格冻结。
- 未完成/BACKLOG：Attack/Hurt/Death 正式动作全集、生产级拓扑/UV/权重/动作清洗、最终帧数/FPS 与正式 ID、逻辑半径/占地（UNSET）。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。


## 09 M1B-R4-A 高保真升级记录（2026-12-22，IN_REVIEW）

- 目标：针对 D-008 根因（primitive/cone/ico + Voxel Remesh + 纯程序化噪点、约 36k 三角、0 Image Texture 节点），升级为高保真建模 + 原创 PBR 材质贴图 + 烘焙 + 完整 UV/骨骼管线，形成第一件古埃及 Age I 村民样板与共享 `tools/art_pipeline/style_kit/`。
- 实现：`style_kit/{textures,materials,modeling}.py`（22 材质×4 图 1024×1024、每材质 4 Image Texture 节点、Subdivision/Bevel/Solidify/Cloth-grid/Curve 工序）；`character_egypt.py` 全面重写（放弃 Voxel Remesh 最终表面；273 源部件；28 骨骼 = 16 核心 + 10 手指 + 2 布料辅助；74,418 顶点/140,204 三角；body/team UV 100%；自动落地校正/穿透审计）；`render_p0.py` 新增 13 视图、Cycles AO 烘焙与审计输出；`atlas_builder`/`asset_validator`/`test_art_pipeline.py`/config v3 同步（Validator 291→308、负向夹具 19→28、既有检查未放宽）。
- 实测：相机标定误差 0.000283/0.000257/0.000254/0.000040 px；方向投影 0.0°；anchor 投影 0.000198 px；逐帧穿地 2e-06 px；四动作 8 方向 544 帧（Idle8/Walk10/Gather8/Build8），高度 Idle 144–155 / Walk 140–156 / Gather 134–160 / Build 134–160 px；Team Mask 5.169%–9.589%；全量渲染 53.90 s；Cycles AO 2.0624 s；Godot 4.8 隔离原型 `GODOT_PROTOTYPE_OK clean=6 annotated=6 failures=0`（`DIRECTION_ANIMATION_SWITCH 64/80/64/64`、`QUALITY_TIER_CHECK pass=true`、`GODOT_ISO_CALIBRATION 0.0`、`TERRAIN_AUTOTILE_CHECK 529 cells`）；`VALIDATOR_PASS checks=308 failed=0`。
- 状态：**IN_REVIEW/REWORK**；2026-12-23 项目负责人视觉复核 **U-D1（M1B-R4-A）= C / REWORK**：模型较 R3-E 有建模升级，但视觉仍呈“积木玩偶/木偶”感，人体基础造型不合格；保持 **IN_REVIEW/REWORK**，不冻结风格、不批量生产、不进入 P1；D-008 保持 REWORK，转入 M1B-R4 造型试点（ART-ROUTE-01 路线门禁，U-D8）；不宣称视觉通过、不冻结风格、不批量生产、不进入 P1；未改正式内容包/产品代码/地图/Schema/ADR/UNSET/`art_assets/**`/`temperate_v1`；未配 LFS；未跑 `--full`。证据 `~/.warfire/smoke/m1b-r4a-villager-20261222/EVIDENCE.md`（SHA-256 `9b218bebad8a31a86843c6e56f68c983d5d79df4891abb40b4c579e1b8fd2792`）。
