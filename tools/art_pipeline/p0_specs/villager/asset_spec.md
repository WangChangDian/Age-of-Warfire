# P0 美术资产生产任务书：古埃及 Age I 基础村民/工人

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 本轮对应 M1B-R3-A（U-D1=A 后按 A/B/C、ART_DIRECTION、P00–P15 重做村民并修正八方向映射）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.egypt.age1.villager`
- 中文名：古埃及 Age I 基础村民/工人（8 方向 Idle/Walk/Gather/Build）
- 类别：单位 / 可复用基础角色
- 文明：古埃及（P1 首个垂直切片）；时代：Age I「尼罗聚落」
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R2 阈值/披露同步；2026-12-22 M1B-R3-A 方向与模型/动作/视图重做）
- 对应章节：ADR-0018、ADR-0019、A v1.5 §9–14、B v1.5 §3/§3A.3/古埃及 §02/04/07/§13、P00/P01/P12/P13/P14/P15、ART_DIRECTION、ASSET_SPECIFICATION、ANIMATION_GUIDELINES
- 参考方式：以文本 `asset_spec` + 规范 + Blender 自产预览迭代；仓库 `art_assets/480p/02_civilizations/egypt/` 下不存在 `egypt_villager` 参考图目录，生成脚本未读取/引用/嵌入任何参考图或 AI 精灵帧；输出全部为原创程序化几何/材质。古埃及图鉴 5 张与 `images/02/media/image2.jpg` 的路径/SHA-256/参考点见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md) §1；`art_assets` 参考图元数据/README/LFS 按 U-D2 暂缓。

## 02 视觉设计
- 风格：2.5D 半写实历史幻想、精致手绘材质、真实三维体积与文化辨识度、清晰轮廓、移动端小尺寸可辨；避免 Q 版/过大头/纯色玩具低模。
- 历史/文化候选：古王国至新王国早期聚落的原创综合造型；暖赭肤色、亚麻白头巾与褶裥短裙、青金石蓝/赭红/砂岩金分层宽领（usekh）与蓝前板、凉鞋、左髋编篮、右手木柄青铜锄；不添加王冠、重甲、魔法装备或未定义武器。
- 人体比例：自然 A-Pose 基模；头/颈/肩/胸/腰/髋/上臂/前臂/手/腿/脚连续体素融合皮肤网格 + 平滑骨骼权重；总高约 **1.78 世界单位**（标准相机下约 139–141 px，场景帧可见高度约束 128–160 px；最终比例 UNSET）。
- 组件：贴合头部的条纹亚麻头巾（cap/back drape/knot/side lappets）、四层宽领+珠饰、褶裥短裙/侧裹/前片/蓝前板、凉鞋（鞋底/脚背带/踝带）、左髋编篮（编织体/木沿/提手/亚麻布）、右手锄具（木柄/握把/青铜刃/刃缘/绑扎）。
- 材质：皮肤（暖棕，roughness 0.62）、亚麻（米白，0.88–0.91）、青金石蓝（0.66–0.72）、赭红（0.80）、砂岩金（0.46/metallic 0.22）、青铜（0.37/metallic 0.68）、棕榈木（0.84–0.87）、皮革（0.86）、编织（0.90）、队色布（0.90）；保留程序化 noise/bump 层次，避免塑料感。
- 队伍色区域：**仅头巾带（headcloth headband）、腰封/腰带、侧前垂布条及尾、左上臂带、右腕带**为局部 Team Color Mask（贴合布料的窄局部）；禁止整人 Tint/整身换色/身体外粗环；皮肤、亚麻、金属、木材、眼部保持原色。低饱和染布效果保留布料明暗。
- 原创声明：全部几何、材质、动画、视图由本项目 Blender Python 程序化原创生成，不复制任何商业游戏资产、图片、字体或外部贴图。

## 03 建模要求
- 可编辑 `.blend`：`EgyptVillagerRig` 仍为 **16 骨骼**（root/pelvis/spine/head/双臂/双手/双腿/双足），本轮未增删骨骼；A-Pose 手臂外展；躯干与四肢由解剖体块经体素重网格融合为连续皮肤网格并平滑蒙皮；服饰、头巾、领饰、凉鞋、编篮、锄具为独立分层部件后并入主体网格。
- 队伍色部件单独保留为独立网格对象 `Villager_Team`，仅覆盖上述局部布料区域。
- 本机证据 `.blend`：`~/.warfire/smoke/m1b-r3-work-20261222/sources/egypt_villager.blend`（工作证据目录；旧目录只读保留，旧二进制证据已覆盖，仅剩 3 份 EVIDENCE 文本快照）。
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
- 局部队伍色 Mask 阈值：opaque bbox 覆盖比例 **0.03–0.10**（不放宽）；四动作全 272 帧实测 4.97%–9.88%（最小 `gather/S/f5`，最大 `idle/E/f4`）。
- P01/P14/P15 交付视图（写入 config/Manifest，位于新工作目录 `runtime/villager_views/` 与 `previews/villager_views_sheet.png`）：
  - `front_orthographic`、`back_orthographic`、`left_orthographic`、`right_orthographic`（A-Pose 512×512 正交）；
  - `head_collar_detail`（头巾/面部/宽领 512×512）；
  - `tool_basket_detail`（独立锄具+编篮 512×512）；
  - `material_palette`（共享材质库 10 材质球 512×512）；
  - `team_mask_regions`（1024×512，front S / back N 队色 Mask 区域示意）；
  - `game_view_pose`（256×256 固定 Yaw45/Elev30 游戏视角 idle NE f0）。
- 方向视觉证明：`previews/villager_orientation_reference.png`（逻辑 i/j 轴、屏幕指南针、8 方向箭头、方向表与 N..NW 实际帧）；`previews/villager_{idle,walk,gather,build}_8dirs.png` 严格按 N..NW 顺序。
- 阴影：P0 预览使用独立运行时椭圆阴影；正式阴影策略 UNSET。

## 06 交付要求
- `.blend` 源文件（本机 smoke 归档，不入普通 Git）、原始 272 帧 Beauty + 272 帧局部 Mask、四动作高/低图集（Beauty+Mask 共 16 张）、A-Pose/细节/道具/材质/队色/游戏视图 9 项、Manifest 草案与运行时 Manifest（含方向表与投影校验）、8 方向预览与视图汇总表。
- 自动化检查（`validate_assets.py` v3，`--require-godot-evidence`）：文件存在、方向三向量与真实投影校验、四动作×8 方向×帧数完整、256×256 RGBA/Alpha、无裁切、可见高度 128–160 px、局部 Mask 3%–10%、图集尺寸/cell/scale/filter/哈希、P01 视图清单与文件哈希、Godot 高/低档真实加载与队色像素、sort-key 标记；负向夹具覆盖旧方向表/180° 错表/错帧数/缺动作/缺视图/缺图集/缺 mask/伪造日志。
- 静态守卫：`test_art_pipeline.py` 禁止旧方向常量/重复帧数/硬编码 `atlas_loaded=true`/硬编码 PASS。

## 07 约束
- 不新增农田、木材/石材经济、第三资源、地形高低、船只/海战等停用内容；不得由视觉推导碰撞、速度或地形特权。
- 未获负责人对实际 Godot 画面的 P0 视觉确认前，不冻结最终风格、不批量生产 20 文明/四时代、不删除 `temperate_v1` 旧回退。
- 不写入正式内容包、Catalog Hash、`simulation_version` 或网络协议；不改 `game/**`、`art_assets/**`、A/B/C、P00–P15、ADR、UNSET、正式地图/资源。

## 08 验收状态
- 技术原型：已按 M1B-R3-A 生成并进入 Asset Validator v3（以最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/validator_report.json` 为准）；状态 **IN_REVIEW**。
- 视觉/负责人验收：**待项目负责人确认实际 Godot 画面与渲染图**；不得标为正式美术验收通过或风格冻结。
- 未完成/BACKLOG：Attack/Hurt/Death 正式动作全集、生产级拓扑/UV/权重/动作清洗、最终帧数/FPS 与正式 ID、逻辑半径/占地（UNSET）。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。
