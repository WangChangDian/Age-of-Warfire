# 烽火纪元项目工作日志

> 用途：记录近期任务摘要、关键决策、阶段结果与方案调整。
> 当前基线、设备安装状态、验收事实和未完成项以 [docs/STATUS.md](STATUS.md) 为唯一事实源；更早的逐日详细流水与旧宿主记录已归档到 [docs/archive/history/PROJECT_LOG_HISTORY.md](archive/history/PROJECT_LOG_HISTORY.md)。
> 如方案、验收或环境约束发生变化，必须同步更新受影响的蓝图/规范/ADR、相关测试文档、`docs/STATUS.md`、`docs/ENVIRONMENT.md` 与本日志，禁止只改代码不改方案。

## 1. 工作规则

- 每个功能批次记录目标、关键改动、精简验证结果、问题、方案调整和提交。
- 架构或安全边界变化：先补 ADR，再实施。
- 当前事实只维护在 `docs/STATUS.md`；环境/证书/签名变化同步更新 `docs/ENVIRONMENT.md` 与 `docs/BUILD_SIGNING.md`，不在这里重复维护包哈希和设备状态。
- 测试按“小而准”的针对性测试包执行；只有跨模块/高风险改动或发布候选才升级到完整链路门禁（见 `docs/testing/QUALITY_GATES.md`）。
- 未实际执行的验证必须标记“未执行/待真机”，不得写成通过；自动注入与真实手指严格区分。

## 2. 近期摘要

### 2026-12-21（M1A 环境检查 + M1B P0 古埃及美术与坐标技术验证）

- **M1A 本机生产环境检查（只读）**：确认 macOS 27.2.1 / Apple M5 10 核 / 24 GiB / Metal 4 / 可用约 513 GiB；Blender 5.3.1 arm64（`/Applications/Blender.app/Contents/MacOS/Blender`，不在 PATH）后台执行与 Blender Python 3.13.13 正常；Godot 4.8.stable.official.6b1d9928d 可执行 `--headless --import`，临时验证 `TileMapLayer`/`TileSet` 与 PNG 导入；系统 Python 3.9.6 带 Pillow 11.3.0，Git LFS 3.8.1 可用但仓库未配置 LFS；仓库无既有 `.blend`/`tools/art_pipeline`。环境报告：`~/.warfire/smoke/m1-blender-env-20261221/ENVIRONMENT_REPORT.md`（SHA-256 `668b3a841b11a55ca99c97b2b95e027a77fc3d86b93a42e0b4d227c3aa801de5`）。本轮不安装软件、不建模正式古埃及资产、不运行 `--full`、不提交 Git。
- **M1B 可复用 P0 美术骨架**：新增 `tools/art_pipeline/` 文本脚本/配置/任务书（`blender_batch_render/`、`atlas_builder/`、`asset_validator/`、隔离 `godot_prototype/`、`run_godot_prototype.sh`、`test_art_pipeline.py`），支持标定、单资产/单动作/单方向/批量重渲染、统一相机/三点光、透明 RGBA、Alpha RGB 外扩、图集高低档、Manifest 与机器校验。原始 `.blend`、253 张原始 PNG、runtime 259 PNG、Atlas 与 7 张 Godot 运行截图均保存在 `~/.warfire/smoke/m1-p0-egypt-art-20261221/`，不提交普通 Git；当前未配置 Git LFS（后续建议外部版本化对象存储或经批准后再配置 LFS）。
- **相机/尺度/坐标标定 PASS**：固定 Orthographic、世界 Yaw 45°、Elevation 30°、128×64 2:1 菱形网格、90.509668 px/世界单位；1280×720 下标定最大地面投影误差 0.000283 px、脚底锚点误差 0.000257 px、2×2 footprint 角点误差 0.000254 px、1 世界单位高度误差 0.000040 px（阈值 0.05 px）。Godot `TileMapLayer` 与产品 `WarfireMapProjection` 映射最大误差 0.000000000 px、cell 往返误差 0.0、529 tiles。
- **P0 样张与 8 方向**：生成古埃及 Age I 原创低模村民（16 骨骼、8 方向 × Idle 6 帧 / Walk 8 帧，共 112 Beauty + 112 局部队色 Mask 帧，256×256 RGBA，锚点 (128,208)，局部 Mask 约 15.6%–21.5% opaque 像素）、城镇中心静态样张（512×512，锚点 (256,376)，game/mask/front ortho/plan，3×3 仅视觉占位），以及棕榈树分层（trunk/canopy/shadow/full，同锚点）、沙漠灌木、岩石、浆果丛、金矿与 10 张 128×64 地表样张/地形图集。全部为 P0 PROVISIONAL，逻辑占地/资源/刷新/地形倍率仍 UNSET，不写入正式内容包或 Schema。
- **稳定基准与真实 Godot 运行**：1280×720、32 samples 代表性场景 Eevee 5 次 median 0.5471s（mean 0.5497s）/ Cycles Metal Apple M5 GPU 3 次 median 2.535s（mean 3.0944s，warm-up 5.3332s 已排除）；默认建议迭代优先 Eevee，Cycles 按需高质量成图。Godot 4.8 隔离原型 `--headless --import` 成功、21 个关键资源加载通过、8 方向 x Idle/Walk 全帧切换 64/64，摄像机/遮挡/队色/画质档位真实运行截图 7 张（1280×720 标准/近景与 960×540 标准）已归档并目检修正排版；均为程序化自动截图，不是真机/真实手指人工验收。
- **验证与边界**：`asset_validator --require-godot-evidence` **PASS 88/88（250 runtime files）**，覆盖帧/方向完整、RGBA/Alpha、无裁切、局部队色 Mask、棕榈树冠透明边缘（2056 semi-transparent px，mean luma 0.30919，极端黑白比 0.0）、过渡对比、哈希/引用与 7 张 Godot 截图/日志标记；`tools/art_pipeline/test_art_pipeline.py` 通过；最终 `tools/ci.sh` 快速门禁 PASS（日志 `~/.warfire/smoke/m1-p0-egypt-art-20261221/logs/ci_quick.log`，未跑 `--full`）。未修改产品代码/内容包 0.2.1/Catalog Hash/`simulation_version`/协议/Schema/AIProfile/正式地图或资源，未删除 `temperate_v1` 回退，未运行 `tools/ci.sh --full`。P0 技术原型完成但视觉/风格仍**待项目负责人确认实际 Godot 画面**，未批量生产。证据：`~/.warfire/smoke/m1-p0-egypt-art-20261221/EVIDENCE.md`（SHA-256 `2290cace8d4b568ae8350585f92e60afe036df8080f644d249b49ac936d34330`）。

### 2026-12-22（M1B-R3-C：按 P06–P11 / C 重做地表与自然/资源样张，状态 IN_REVIEW）

- **范围**：按 P06/P07/P08/P09/P10/P11、C v1.2 §05/§15–22、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION 重做地表与自然/资源；工作目录续用 `~/.warfire/smoke/m1b-r3-work-20261222/`；旧证据只读；仅提交文本，不改 `game/**`、内容包/Schema/协议/地图、A/B/C、P00–P15、ADR/UNSET、`art_assets/**`、`temperate_v1`；未提交二进制/未配 LFS；未跑 `--full`，`tools/ci.sh` 留任务 E。
- **地表**：新增 `tools/art_pipeline/terrain_builder/build_terrain_tiles.py`（由 `render_p0.py --mode assets --asset terrain` 调用）：先以整数频率周期正弦场生成 sand/grass/shallow_water **512×512 无缝正俯视母版**（seam 指标≈内部相邻像素差），再按 4×4 宏单元转换 **128×64** 2:1 等轴测 RGBA 瓦片：48 张基础变体（每地形 16 个）+ 2 张旧左右过渡样张 + 45 张连接瓦片（grass_sand / sand_water / grass_water 各 mask 01–15；直边 4/外角 4/内角 2/T 形 4/十字 1；单侧叠加连续波浪遮罩、边缘匹配邻居纯色）+ 1 张三地形交汇 `triple_junction_sand_grass_water` = **96 格**；地形图集保持单行 strip 结构并扩展为 **12288×64**。预览 `terrain_topdown_masters.png`、`terrain_tile_samples.png`、`terrain_mosaic_check.png`（21×21）、`terrain_triple_junction_sample.png`。
- **Godot 自动连接**：`main.gd` `_terrain_type(i,j)`（水带/水塘/沙带/草地，优先级 grass<sand<water）+ `_terrain_tile_name(i,j)` 四邻边 bitmask 选择基础宏变体或连接瓦片；`_build_tilemap` 支持 96 格图集并输出 `TERRAIN_AUTOTILE_CHECK base_cells=469 grass_sand_edges=23 sand_water_edges=21 grass_water_edges=16 used_cells=529 ok=true`；1280×720/960×540/21×21 拼接目检无明显格线/棋盘/菱形边框；TileMapLayer↔`WarfireMapProjection` 标定保持 0 / 529。
- **自然/资源**：棕榈树重做（14 段弯曲树干 + 13 道凸起叶痕环 + 叶鞘/根盘；三圈 21 片 V 折面锯齿羽叶+中肋+扭转+4 串椰枣；`variant_a`/`variant_b` 轻微差异；保留 trunk/canopy/shadow/full 同锚点 384×448/(192,392)）；沙漠灌木（9 主茎+27 侧枝+约 108 片扁平叶簇+干穗）；岩石（6 主岩块 subdivisions 2–3 + 7 碎石，四色风化砂岩，与金矿区分）；浆果丛（26 叶簇+4 核心+56 颗红/橙/紫红浆果+成对果，食物视觉可读）；金矿（7 暗岩/赭岩 + 4 石英脉/2 石英块 + 14 亮金块 metallic 0.80/emission 0.16 + 4 金脉板，明显区别于普通岩石）；均保持 256×256/(128,192)、独立软阴影、无裁切；每资产返回共享材质 palette 并渲染 front/side/top/material_detail 4 张 384×384 视图（共 20 张），`previews/environment_views_sheet.png` 汇总。
- **校验/负向夹具**：Validator v3 增加 `terrain_connection_contract`（3 对×15 mask、5 类形状、16 宏变体、triple）、`terrain_connection_coverage`、`terrain_topdown_masters`（512×512+哈希+seam 指标）、`terrain_connection_edge_semantics`（逐 mask 比对 center/overlay 母版均值）、`terrain_triple_junction_tile`、`palm_tree_variants`、`palm_tree_layers_no_crop`、5 资产 `environment_views_*`/`environment_view_*`；`test_art_pipeline.py` 新增 `missing_connection_tile`、`missing_env_view` 负向夹具（总 `negative_fixtures=16`）与静态守卫（96 格/连接契约/视图契约/`terrain_builder` 调用/Godot autotile 文案/5 份环境 spec）；6 份 `p0_specs/{terrain_samples,palm_tree,desert_shrub,rock,berry_bush,gold_mine}/asset_spec.md`、`PROMPT_COMPLIANCE_M1B-R3.md`、README 同步。
- **验证**：Blender 分别执行 `--mode assets --asset terrain|palm_tree|desert_shrub|rock|berry_bush|gold_mine --samples 20` 全量成功；`atlas_builder` → `runtime_files=699 atlases=17`；Godot 4.8 `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`（`TERRAIN_AUTOTILE_CHECK`、`DIRECTION_ANIMATION_SWITCH`、`GODOT_ISO_CALIBRATION`、`QUALITY_TIER_CHECK` 全通过）；Asset Validator v3 **287/287 PASS**；`test_art_pipeline.py` 通过（16 负向夹具）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/EVIDENCE_M1B-R3-C.md`。
- **状态与未完成**：提交 `fix(art): M1B-R3-C 按文档重做地表与自然样张`，状态 **IN_REVIEW**；道路/桥梁/沼泽/完整水岸/全部主题组合、水波动画、4–8 全棕榈变体、灌木/岩石/资源变体与耗尽态、逻辑地形映射（UNSET）列 BACKLOG；未完成：Godot 07 指南针/三档缩放/最终 clean+annotated 截图与最终全量证据 `m1b-r3-egypt-art-20261222/`（任务 E）；未运行 `tools/ci.sh` 或 `--full`。

### 2026-12-22（M1B-R3-B：按 P03/B 重做古埃及 Age I 城镇中心，状态 IN_REVIEW）

- **范围**：按 U-D1=A 与 P00/P03/P14/P15、A v1.5 §10–14、B v1.5 §3.2/§3A.6/古埃及 §02/04/07、ART_DIRECTION/ASSET_SPECIFICATION 重做城镇中心；工作目录续用 `~/.warfire/smoke/m1b-r3-work-20261222/`；旧证据只读；仅提交文本，不改 `game/**`、内容包、Schema/协议/地图、A/B/C、P00–P15、ADR/UNSET、`art_assets/**`、`temperate_v1`，不提交二进制/不配 LFS，不跑 `--full`，`tools/ci.sh` 留任务 E。
- **模型重做**：Age I 泥砖行政院/院落（厚实收分围墙、角楼/雉堞、中央门楼/深门洞/木门/台阶、退台主厅+上层屋顶室、棕榈木屋顶梁、木柱门廊、蓝/绿松石/赭红/亚麻白条纹遮阳棚+垂幔、两条蓝布门旗、陶罐/编篮/亚麻袋/木箱）；**移除旧展示底座（Plinth_Lower/Upper+镶条）与门楣太阳徽记/光芒**，改为围墙内贴地同材质夯土院落地面 `Base_CourtyardFloor`，不形成展示底板；无方尖碑/塔门/多柱大厅/巨型神庙；地面接触阴影分离为 `town_center_shadow.png`（主 sprite 不含阴影）。`assets_egypt.py` 抽出共享 `create_town_center_materials()`，`create_town_center(include_groups=...)` 支持 6 组结构拆分。
- **画布/footprint/视图**：归一化接地后按 XY 1.60 / Z 1.62 缩放，总高 `3.6855` 世界单位；画布 **768×768**、锚点 **(384,560)**、`front_axis=local_+Y`；视觉 footprint 对齐 B 5×5 推荐基线（640×320 px 菱形），`visual_footprint_cells=[5,5]`、`visual_footprint_status=PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA`、`logical_footprint=UNSET`；sprite alpha bbox `(94,207,674,704)`（580×497 px）位于 5×5 菱形与留白内；队色仅两条门旗，Mask 实测 **1.42%**（2557/179973），阈值 0.002–0.05 未放宽。P03 全部视图：front/back/left/right/plan 512×512、结构拆分 `town_center_breakdown.png` 1920×1360（6×640×640 子系统面板：walls/gate/main_hall/roof_beams/awning/props）、材质细节板 `town_center_materials.png` 768×512（12 材质）、`team_mask_regions.png` 1024×512；previews `town_center_views_sheet.png`、`town_center_breakdown.png`、`town_center_materials.png`；Manifest 记录 `views`/`preview_sheets`/footprint 字段并同步 config、`p0_specs/town_center/asset_spec.md`、`PROMPT_COMPLIANCE_M1B-R3.md`、README。
- **Godot/校验**：`main.gd` 使用独立 `town_center_shadow.png`、5×5 文案与 `06` gold 5×5 视觉占位（逻辑 UNSET）、标准场景因 5×5 建筑增大调整摆放并修正 960×540/1280×720 裁切（`01/01b/03/06` 目检无裁切）；`build_atlases.py` 合成拆分组/队色区域/视图汇总/材质标签板并更新 `runtime_files=589, atlases=17`；`validate_assets.py` v3 增加 town metadata/sprite footprint bounds/mask PNG/shadow/8 views/breakdown groups/preview sheets 检查；`test_art_pipeline.py` 新增 4 个城镇负向夹具（missing_town_view、old_town_canvas、missing_town_mask、wrong_town_footprint）与静态守卫（禁太阳徽记/展示底座、5×5 契约），共 `negative_fixtures=14` 通过。
- **验证**：Blender `--mode assets --asset town_center --samples 24` 成功；Atlas `runtime_files=589 atlases=17`；Godot 4.8 `GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=5 failures=0`（DIRECTION_ANIMATION_SWITCH 64/80/64/64、QUALITY_TIER_CHECK pass=true、ISO 0.0/529 tiles）；Asset Validator v3 **169/169 PASS**；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/EVIDENCE_M1B-R3-B.md`。
- **状态与未完成**：提交 `fix(art): M1B-R3-B 按文档重做古埃及城镇中心`，状态 **IN_REVIEW**；本轮仍静态单态 normal，normal/damaged/constructing 三态、时代升级外观、建造动画、生产级拓扑/UV 与建筑前景/屋檐分层拆分列 BACKLOG；未完成：地表无缝/连接瓦片、植被/资源重做（M1B-R3-C/D）、Godot 07 指南针/三档缩放/最终 clean+annotated 与最终全量证据目录（任务 E）；未运行 `tools/ci.sh` 或 `--full`。

### 2026-12-22（M1B-R3-A：修正八方向映射并重做古埃及 Age I 村民，状态 IN_REVIEW）

- **范围**：按 U-D1=A 修复 D-007 八方向映射并按 P00/P01/P12/P13/P14/P15、A v1.5 §9–14、B v1.5 §3/§3A.3/古埃及 §02/04/07、ART_DIRECTION/ASSET_SPECIFICATION/ANIMATION_GUIDELINES 重做村民；工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/`；旧证据目录只读保留；只提交文本脚本/配置/规格/文档，未改 `game/**`、内容包、Schema/协议、A/B/C、P00–P15、ADR、UNSET、`art_assets/**`、`temperate_v1`，未跑 `--full`，`tools/ci.sh` 留给任务 E 最终一次。
- **方向修正（D-007）**：`config/p0_egypt_age1.json` 升级 `m1b-p0-egypt-age1-config-v2`，以 `direction_table` 唯一真源记录每方向 `grid_vector`/`blender_world_vector`/`screen_unit_vector`（N 屏幕正上、S 正下、E 右、W 左）；删除 `character_egypt.py` 中重复 `DIRECTION_VECTORS` 与 `ANIMATION_FRAME_COUNTS`；`render_p0.py` 在真实 Orthographic Yaw45/Elev30 相机下用 `world_to_camera_view` 投影 rig 本地 +Y 前向，8 方向最大夹角 `0.0°`（容差 0.5°），写入 Manifest `direction_validation` 并打印日志；Validator 独立重算三向量并校验，`old_direction_table` 与 `wrong_180_direction_validation` 负向夹具必须失败。`previews/villager_orientation_reference.png` 目检确认 N=背面、S=正面、E=右侧、W=左侧；四动作 `previews/villager_*_8dirs.png` 严格 N..NW 顺序。
- **村民重做**：自然 A-Pose、16 骨骼、体素融合连续皮肤 + 平滑权重；贴合条纹亚麻头巾（cap/back drape/knot/lappets）、四层 usekh 宽领+珠饰、褶裥短裙/侧裹/蓝前板、凉鞋、左髋编篮、右手木柄青铜锄；材质区分皮肤/亚麻/青金石/赭红/砂岩金/青铜/棕榈木/皮革/编织/队色布；队色仅头巾带/腰封/侧垂饰+尾/左上臂带/右腕带，全 272 帧 Mask 实测 **4.97%–9.88%**（阈值保持 3%–10%）；总高 `1.78` 世界单位（≈141 px），帧高实测 **129–160 px**；新增 Idle 8f@8FPS、Walk 10f@10FPS、Gather 8f@8FPS、Build 8f@8FPS 全 8 方向（共 272 Beauty + 272 Mask 帧）；P01 视图 9 项（front/back/left/right/head_collar_detail/tool_basket_detail/material_palette/team_mask_regions/game_view_pose）与 `previews/villager_views_sheet.png`；高/低图集 4 动作×high(256,1.0,linear)/low(128,2.0,nearest)×beauty+mask=16 张；新增 `p0_specs/PROMPT_COMPLIANCE_M1B-R3.md` 并全量更新 `p0_specs/villager/asset_spec.md`、README。
- **验证**：Blender 5.3.1 全量重跑标定（最大误差 0.000283 px）、全量资产（村民 544 帧 + 城镇中心/环境/资源/地表）、1280×720/32 samples 基准（Eevee median `0.6507s` / Cycles Metal median `2.1081s`，相对 M1B-R2 `0.5995s`/`2.0054s` 约 +8.5%/+5.1%，如实记录）；Atlas 重建 578 runtime files/17 atlases；Godot 4.8 隔离原型四动作切换 `idle 64 / walk 80 / gather 64 / build 64` 通过、`QUALITY_TIER_CHECK`/`GODOT_ISO_CALIBRATION` 通过、6 clean + 5 annotated 截图重生成（07 与最终版由任务 E 重拍）；Asset Validator v3 **158/158 PASS**（578 runtime files）；`test_art_pipeline.py` 通过（10 个负向夹具，静态守卫禁止旧方向常量/重复帧数/硬编码 `atlas_loaded=true`/硬编码 PASS）；`verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。
- **状态与未完成**：提交 `fix(art): M1B-R3-A 修正八方向映射并重做古埃及村民`，状态 **IN_REVIEW**；待项目负责人/独立复核确认 D-007 与村民视觉；未完成：城镇中心（P03/去展示底座/5×5 视觉 footprint）、地表无缝与连接瓦片、植被/资源重做（M1B-R3-B/C/D）、Godot 07 指南针/三档缩放/最终全量证据 `m1b-r3-egypt-art-20261222/`（任务 E）；Attack/Hurt/Death 等 BACKLOG；未按 `--full` 或 `tools/ci.sh` 运行。

### 2026-12-22（DEV-BASELINE：已连接真机现状核验，状态 IN_REVIEW）

- **范围**：只读核验已连接真机对仓库已有测试包的安装/冷启动现状，不重新打包、不改签名、不清空用户数据、不运行 `tools/ci.sh --full`；证据 `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`（SHA-256 `62a9c57d241e6698fa21261bd585918c2ce1b510c31a3a4b96d406c04230881f`）。未改 `game/**`、内容包、Schema/协议、ADR、A/B/C、UNSET、`art_assets/**`、`temperate_v1`。
- **连接事实**：`adb devices -l` 仅列出 OPPO PFVM10（`ONUCBAGQTWQGGIJB`，Android 12 / API 31，构建 `PFVM10_11_C.29`）；`idevice_id -l` 列出 `00008030-0009203A263B402E`，`xcrun devicectl list devices` 为 `available (paired)` iPhone 11（`iPhone12,1`，iOS 27.2.1 Build `24B156`）；Xiaomi `e0ca50c3`（及 `581a52db`）本轮未连接，如实记录未复核。
- **OPPO PFVM10**：仓库已有 `game/godot/build/android/uiux-third-batch1-20261218-005702/Warfire.apk` 存在，SHA-256 `24695bc6d4b558d3a4c43c59222d305d1f5495718c6b8bb1de2ef7375d0e0fd8` 与 `docs/STATUS.md` 记录一致。安装前设备内 `base.apk` SHA-256 为 `e8236308b36266f0009b0b1e202d124e4a9348dc5e5d524fce418bd66ec3e497`（对应历史 `uiux-next-20261217-124000` 包，lastUpdateTime 2026-12-17 12:45:03）；`adb -s ONUCBAGQTWQGGIJB install -r` 增量安装成功（`Install command complete in 1965 ms`，退出码 0，未清数据）；安装后设备内 `base.apk` 哈希与仓库 APK 一致（`24695bc6…0fd8`）、`lastUpdateTime=2026-12-22 03:13:43`；`am start -W -n com.warfire.game/com.godot.game.GodotAppLauncher` 冷启动成功（`Status: ok`、`LaunchState: COLD`、`TotalTime: 2516 ms`，PID `28309`，`mResumedActivity=com.warfire.game/com.godot.game.GodotAppLauncher`）；设备截图显示 Boot 大厅 v0.1.0；logcat 无 `FATAL EXCEPTION`（Godot 4.8.stable.official.6b1d9928d / OpenGL ES 3.2 Mali-G57 MC2；仅有系统/驱动 `OpenGLRenderer: fbcNotifyFrameComplete / fbcNotifyNoRender` 非致命警告）。
- **iPhone 11**：仓库已有 `game/godot/build/ios/uiux-third-batch1-local-20261218-012846/Warfire.ipa` 存在，SHA-256 `90647834fb3ddaf720328f4a7a2774b1f81992ac3928267c17fc7d6e0ea2cb72` 与 STATUS 记录一致；`devicectl device info apps` 显示安装前已存在 `Warfire` `com.warfire.game` `0.1.0 (1)`；用仓库已有 IPA 执行 `xcrun devicectl device install app` 成功（未重签名、未清数据），`xcrun devicectl device process launch` 启动成功（退出码 0；PID `11245`，`.../Warfire.app/Warfire`）；`xcrun devicectl device capture screenshot` 截图（1792×828）显示 Boot 大厅 v0.1.0；`idevicescreenshot` 因 screenshotr 服务不可用失败，已改用 devicectl 截图并保留失败日志。
- **边界与状态**：仅验证已有包自动安装/冷启动/进程/大厅首屏，**不是产品级 QA 或人工验收**；未做对局/联机/音频听感/真实手指/性能测试。更新 `docs/STATUS.md` §2/§3/§5、[docs/management/TASK_BOARD.md](management/TASK_BOARD.md)（DEV-BASELINE 标 IN_REVIEW、GOV-001 回填 `3468fca`）、[DEFECT_REGISTER.md](management/DEFECT_REGISTER.md)（D-012 已核验，标 IN_REVIEW 待复核）、[REVIEW_LOG.md](management/REVIEW_LOG.md) 与 `SHA256SUMS.txt`；提交 `docs(qa): 记录已连接真机基线状态`，验证 `verify_sha256sums.py`、`check_docs_links.py`、`git diff --check` 通过。

### 2026-12-22（GOV-001：建立 docs/management 过程台账并同步环境/状态事实）

- **管理台账**：按项目负责人决策 U-D3 新建 `docs/management/`：[README.md](management/README.md)（用途、权威关系：AGENTS > ADR > A/B/C > 规范；STATUS=当前事实；management=过程台账；archive=历史；状态机 `PLANNED/IN_PROGRESS/IN_REVIEW/REWORK/VERIFIED/DEFERRED/BLOCKED`，执行者只能标自身交付 `IN_REVIEW`，`VERIFIED`/`CLOSED` 仅项目负责人或独立复核填写）、[TASK_BOARD.md](management/TASK_BOARD.md)（登记 M1A/M1B/M1B-R/M1B-R2/M1B-R3-A/B/C/D/GOV-001/DEV-BASELINE/BLD-CAP-01/02/03 与 BACKLOG 建筑三态/动作全集/20 文明/完整变体/道路桥水岸/正式内容接入/art_assets 存储等）、[DEFECT_REGISTER.md](management/DEFECT_REGISTER.md)（D-001～D-012 及证据/根因/下一步）、[REVIEW_LOG.md](management/REVIEW_LOG.md)（M1B 首轮、M1B-R、M1B-R2 技术收口、U-D1=A 视觉不通过的独立复核记录与后续模板；明确执行者自检 ≠ 独立复核）、[DECISIONS.md](management/DECISIONS.md)（U-D1=A、U-D2 暂缓 DEFERRED、U-D3、U-D4/U-D5 已授权后续专项、2026-12-22 真机连接事实与固定边界）。
- **U-D1=A 已登记**：M1B-R2 仅接受为“技术样张”，视觉方向不批准；D-007 八方向视角映射错误（N 当前朝向相机、整组反向 180°，`config` 与 `character_egypt.py` 存在重复错误常量）与 D-008 P0 模型未按文档/提示词构造（风格、P01/P03/P06–P11 交付视图、P03 无关展示底座、城镇中心 5×5 视觉 footprint、P09 无缝与连接瓦片、B §3.6 帧数/Gather/Build 动作等）保持 OPEN，排期 M1B-R3-A/B/C/D；D-004（`art_assets` 参考图存储/README/元数据/LFS）按 U-D2 登记 DEFERRED，本批未改 `art_assets/**`、未配置 LFS。D-009（management 缺失）与 D-011（ENVIRONMENT 缺 M1 环境事实）本批处理后记 `IN_REVIEW`，不自行关闭。
- **环境事实同步**：`docs/ENVIRONMENT.md` 补充 2026-12-22 实测 Blender 5.3.1 arm64（`/Applications/Blender.app/Contents/MacOS/Blender`，build `6dba84d904e6`）、Godot 4.8.stable.official.6b1d9928d、`/usr/bin/python3` 3.9.6 + Pillow 11.3.0 / NumPy 2.0.2、Node v24.24.0 / npm 11.12.1、Xcode 27.3（27C47）、可用磁盘约 522 GiB、真机工具与 2026-12-22 连接事实（OPPO PFVM10 `ONUCBAGQTWQGGIJB`、iPhone 11 `00008030-0009203A263B402E` 已连接；Xiaomi `e0ca50c3` 未连接）；如实记录 `uv` **未安装**、`~/.warfire/env/` 不存在、U-D4/U-D5 授权工具（Blender MCP / 本地 Image-to-3D）尚未安装，未提前写“已安装/可用”。`docs/INDEX.md` 2.1 增加 `docs/management/README.md` 入口。
- **状态同步**：`docs/STATUS.md` 记录 M1B-R2 技术收口经独立复核通过、项目负责人 U-D1=A 视觉方向不批准、后续 M1B-R3 计划与台账入口；产品代码基线保持 `0369aa87827779a92a21312ec803272aa37c8438` 不变。本批仅修改 `docs/**` 与 `SHA256SUMS.txt`，未改 `game/**`/内容包/Schema/协议/ADR/A-B-C/P00–P15/UNSET/`art_assets/**`/`temperate_v1`，未提交二进制、未运行 `tools/ci.sh --full`。
- **验证**：`python3 tools/verify_sha256sums.py`（tracked-coverage=complete）、`python3 tools/check_docs_links.py`、`git diff --check` 通过；提交 `docs(management): 建立任务板、缺陷台账与评审记录`。

### 2026-12-22（M1B-R2 P0 证据与校验收口，状态 IN_REVIEW）

- **范围与边界**：仅完成 M1B-R2 的 P0 证据与校验收口；不重做已提交的村民/城镇中心/地表模型，不改产品代码/内容包/Schema/协议/地图/A-B-C/ADR/UNSET/`art_assets/**`，不提交任何二进制或大 `.blend`/原始帧/大 Atlas；`temperate_v1` 未改动。新证据目录 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/`（状态 **IN_REVIEW**）；旧目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留，旧 M1B 二进制证据已被覆盖且无法恢复，仅剩 `EVIDENCE.md`、`EVIDENCE_20261221_initial.md`、`EVIDENCE_20261222_pre_final.md` 三份文本快照。
- **Mask 阈值收紧**：`config/p0_egypt_age1.json` 中村民 `team_mask` 收紧为 0.03–0.10、城镇中心为 0.002–0.05，其余阈值未放宽。`character_egypt.py` 收窄队色悬挂腰带/腰带/头巾带网格，重渲染全部 112 帧后村民 Mask 实测 6.26%–9.95%（最大 `idle/NW/f3` 471/4732=9.954%，全部 ≤10.00%）；城镇中心实测 1.32%（1040/78667）。
- **D-002 关闭**：`godot_prototype/main.gd` 的 High/Low 档分别加载对应 beauty+mask 图集并应用 `team_tint.gdshader` 与队色（High 蓝 / Low 红）；`QUALITY_TIER_CHECK` 的 `high_atlas_loaded`/`low_atlas_loaded`/`high_mask_loaded`/`low_mask_loaded` 由实际加载结果、尺寸、`cell_px=256/128`、`display_scale=1.0/2.0`、`filter=linear/nearest` 与 shader 材质校验计算，缺失/不符调用 `_fail`，移除硬编码 `true`；`05` clean 截图下半区 High/Low 角色真实显示局部队色，Validator 增加下半区蓝/红像素计数检查。
- **D-005 关闭**：日志改名为 `TREE_SORT_KEY_POSITION_CHECK` / `BUILDING_SORT_KEY_POSITION_CHECK` 并注明 `sort_key_position_only_not_pixel_occlusion_assertion`；EVIDENCE 明确其仅验证 sort-key 位置关系，不再列为像素级遮挡排序自动断言，遮挡观感由 annotated 截图人工目检。
- **截图与预览**：`screenshots/` 改为 6 张无大块英文技术说明条的 clean 真实 Godot 4.8 视口截图（01 标准 1280×720、01b 标准 960×540、02 树遮挡近景、03 建筑遮挡近景、04 八方向 Idle/Walk、05 队色与高/低档）；`annotated/` 保存 5 张技术标注图（02/03/04/05 与 `06_grid_calibration_annotated_1280x720.png`）。`previews/` 新增 `terrain_mosaic_check.png`（21×21 地表大范围拼接检查）与 `m1b_vs_m1b_r_comparison.png`（M1B vs M1B-R 对比，仅评审、标注非运行时资产；M1B 参考从 git `0f3d8d3` 脚本在仓外临时目录重渲染，M1B-R 参考取旧目录只读 runtime），并保留 3 张 M1B 参考源图于 `previews/m1b_initial_reference/`。
- **参考图披露**：EVIDENCE 新增“参考图来源记录”，按仓库真实文件列出 `art_assets/480p/02_civilizations/egypt/` 下 5 张 480p 参考图的相对路径、SHA-256 与参考点；`egypt_villager` 参考图目录不存在；仅 `egypt_town_center_a1` 参考图在本轮被人工打开查看；生成脚本未读取/引用/嵌入/采样参考图，输出仍为原创程序化几何/材质，未复制或嵌入参考图像素。同步更新 README §1/§9 与两份 `p0_specs`，消除“未使用 AI 概念图/不使用参考图”旧表述冲突。
- **Validator 与负向测试**：`validate_assets.py` 改为实质校验（图集存在/尺寸/cell/display_scale/filter/mask 哈希与尺寸、clean/annotated 分组与尺寸/非空白、clean 与 annotated 哈希不同、05 下半区队色像素、`QUALITY_TIER_CHECK` 真实计算数值、sort-key 标记、无失败/无旧遮挡断言标记）；`test_art_pipeline.py` 新增 5 个临时目录负向夹具（缺高档图集、缺低档图集、错误 cell、缺 mask、伪造日志标记）要求 Validator 非零失败，并增加 `main.gd` 禁止硬编码 `atlas_loaded=true` 字面量与 sort-key 标记静态守卫。
- **验证结果**：Blender 5.3.1 重跑标定（最大误差 0.000283 px）、全量资产与 1280×720/32 samples 基准（Eevee 5 次 median 0.5995s、Cycles Metal 3 次 median 2.0054s，warm-up 已排除）；Atlas 重建 250 runtime files/9 atlases；Godot 4.8 隔离原型导入/运行通过（21 资源加载、映射误差 0.0、529 tiles、8 方向全帧切换 64/64、6 张 clean + 5 张 annotated 真实截图重新生成）；Asset Validator 在全部重跑后 **105/105 PASS**（250 runtime files）；`test_art_pipeline.py`、`verify_sha256sums.py`（tracked-coverage=complete）、`check_docs_links.py`、`git diff --check` 与最终一次 `tools/ci.sh` 快速门禁（未跑 `--full`）通过。日志与全部新产物 SHA-256 见新证据 `EVIDENCE.md`。
- **状态**：**IN_REVIEW**；P0 视觉/风格仍**待项目负责人实际查看 clean/annotated 截图与预览后确认**；未批量生产、未冻结最终风格、未删除 `temperate_v1`；未修改产品代码/内容包/Schema/协议/地图/A-B-C/ADR/UNSET/`art_assets/**`；未运行 `tools/ci.sh --full`、真机/人工测试、LFS 配置或外部素材导入。

### 2026-12-22（M1B-R 古埃及 P0 视觉重做收口与证据链同步）

- **视觉重做**：在不改产品代码/内容包/Schema/协议的前提下，对 `tools/art_pipeline/` P0 样张做视觉重做并同步证据链。村民 `character_egypt.py` 改为由重叠解剖体块经体素重网格融合的连续皮肤网格 + 16 骨骼平滑蒙皮权重，亚麻短裙/条纹头巾/宽领饰/凉鞋/编篮/锄具为分层部件，队伍色独立网格仅含头巾带、腰带与侧垂饰、左上臂带、右腕带；总高 1.805 世界单位（141.48 px），局部 Mask opaque 覆盖 6.47%–10.10%。城镇中心 `assets_egypt.py` 重构为收分围墙/角楼/门楼/退台主厅/条纹遮阳棚/院落陶罐编篮等层次，总高 2.49；仅两条门旗布面为局部 Mask（1.32%），并在 Mask 渲染时隐藏软阴影避免污染覆盖率。`mesh_helpers.py` 新增 `add_solidify`/`join_and_voxel_remesh`；`render_p0.py` 同步 Manifest 的 rig/队伍色描述。
- **文档与任务书同步**：更新 `p0_specs/villager/asset_spec.md`（高度/建模/队伍色区域）、`p0_specs/town_center/asset_spec.md`（组件/高度/门旗 Mask）、`tools/art_pipeline/README.md` 验证快照、`docs/STATUS.md` 当前事实与限制，并更新 `SHA256SUMS.txt` 对应条目。本机证据 `~/.warfire/smoke/m1-p0-egypt-art-20261221/EVIDENCE.md` 重写为最终状态（初版快照 `EVIDENCE_20261221_initial.md` SHA-256 `2290cace8d4b568ae8350585f92e60afe036df8080f644d249b49ac936d34330`；收口前快照 `EVIDENCE_20261222_pre_final.md` SHA-256 `41b74b7c83f99730ced8e0377f48e36508bf7c512fa2f96c3066bb120403c440`；最终 EVIDENCE SHA-256 `8949a7b4610aef27873ed3442a7d685fb29edbe9cf17c13e6404e97aec2630e8`）。
- **验证结果**：Blender 5.3.1 重跑标定（最大误差 0.000283 px）、资产与 1280×720/32 samples 基准（Eevee 5 次 median 0.7663s、Cycles Metal 3 次 median 3.4707s，warm-up 已排除）；Atlas 重建 250 runtime files/9 atlases；Godot 4.8 隔离原型导入/运行通过（21 资源加载、映射误差 0.0、8 方向全帧切换 64/64、7 张真实截图重新生成）；Asset Validator 在全部重跑后 **88/88 PASS**；`tools/art_pipeline/test_art_pipeline.py`、`tools/check_docs_links.py`、`tools/verify_sha256sums.py`（tracked-coverage=complete）、`git diff --check`、`tools/ci.sh` 快速门禁（未跑 `--full`）均通过。
- **边界与状态**：M1B-R 的 4 个生成器脚本、任务书、README、STATUS、PROJECT_LOG 已随用户侧提交 `88c3cc404096495021cc2b832c4994be9099eee0`（`增加部分模型参考图`）入库；该提交同时纳入并行的 20 文明 480p 参考图工作流（新增 107 个 480p 文件与 3 个清单/日志、删除 72 个旧 720p Maya 图），不属于本条目、未回滚或覆盖其产物。该提交未同步 `SHA256SUMS.txt`，本轮已按当前 tracked 树重生成哈希清单（移除 72 个已删除 720p 条目、补齐 110 个新增 tracked 条目、更新全部变更文件哈希）；同步改动（`SHA256SUMS.txt`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`）随本轮收口提交入库并推送，保持工作区干净。P0 视觉/风格仍**待项目负责人查看实际 Godot 截图后确认**，未批量生产、未冻结风格、未删除 `temperate_v1`。

### 2026-12-21（M0 架构治理、文档基线收敛与 ADR 建立）

- 按项目负责人 C1–C10 决策建立 `docs/adr/0015`–`0024` 与 [ADR 索引](adr/INDEX.md)，保留 ADR-0004/0005/0012/0014 历史并精确标注 SUPERSEDED/部分替代范围；目标架构与 P1 过渡分层（Java 21/Netty/WSS/Protobuf/30 Tick/15 Hz P1 后迁移；当前保留 Godot Headless/ENet/20 Tick）。
- 建立 [决策登记](烽火纪元美术与架构/audit/DECISION_REGISTER.md)、[冲突矩阵](烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)、[ID 命名规范](烽火纪元美术与架构/audit/ID_NAMING.md)、[UNSET/DEFERRED 台账](烽火纪元美术与架构/audit/UNSET_REGISTER.md) 与 [M0 变更报告](烽火纪元美术与架构/audit/M0_CHANGE_REPORT.md)。
- 清理 A v1.5 / B v1.5 / C v1.2 的版本/断链/重复引用、P1 古埃及单文明、3V3/600/800 与 4V4 Legacy、双资源/农田/市场/贸易马车、2.5D Blender、平面地图、离线分包/热更新延后、ID 示例、C6 UNSET 与 Godot 4.8 引用；同步 P00–P15/生成器/合集及 Markdown/Word。
- 旧蓝图与现行规范加状态/交叉引用（有效工程合同保留，冲突条款标 TRANSITIONAL/LEGACY/SUPERSEDED）；C6 未确认的常驻/折叠按钮仅登记 UNSET，不改旧 UI 规范、不生成生效 UI 改造任务。
- 边界与验证：只改文档/ADR/索引/校验；不改游戏代码、内容包 0.2.1、Catalog Hash、simulation_version、网络协议、AIProfile、阈值、美术或构建产物；未运行 `tools/ci.sh --full`。最终执行链接检查、SHA256SUMS、字体检查、`git diff --check` 与快速门禁（日志路径与文件清单见 M0 报告）；主治理提交 `855091e46ea16e1b3b6d5fa00fa9f8e640f75f2d`（未执行项不写成通过）。

### 2026-12-21（M0 文档小修补）

- 修正 B v1.5 §2.1 重复编号与重复列出的第二轮文明，按 B 原文名称改为连续 1–5；修正古埃及 §07 残留“沙地移动优势”，改为“遵循统一地形规则、不享有沙地或其他地形特权”；同步扫描未发现需额外改动的明确文明地形特权旧句。
- 清理 README 过期 `摘要（2026-12-17）` 及旧设备/包状态，保留 `docs/STATUS.md` 唯一事实源入口、M0 目标/过渡状态分层和当前能力概览；归档蓝图快照按 a31f033 精确恢复为 98,033 bytes / SHA-256 `660223c8b1c41be653139220342fd3e0a75ee3f91773b640d7be16da1305d2ea`。
- 为 ADR-0015–0024 补齐“备选方案与取舍”“风险与影响”“回滚 / 未采用方案边界”小节，不改状态、编号、替代范围或已确认规则；重新生成 B v1.5 Word，更新 SHA256SUMS。
- 仅执行文档链接、SHA 清单、字体检查与 `git diff --check`；未运行 `tools/ci.sh --full`，本轮为文档-only 不运行快速门禁。具体文件、Word SHA、校验结果与提交哈希见 [M0 变更报告](烽火纪元美术与架构/audit/M0_CHANGE_REPORT.md) §7。

### 2026-12-16

- **P1 三档平衡冻结**：`ai.normal` 作为标准四时代主线，`ai.easy`/`ai.hard` 为早期决战档位；不改内容包、AIProfile、阈值或既有产物。证据 `~/.warfire/smoke/p1-balance-freeze-20261216/EVIDENCE.md`。
- **P2-A/B/C/D 完成**：Godot 客户端接入控制面配置/游客会话、联机大厅与房间 UI、Battle 鲜票重连、资料/战绩面板；控制面增加比赛详情与我的战绩接口。证据 `~/.warfire/smoke/p2-client-control-api-20261216/`、`~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。
- **P2/P3 LAN 验证**：完成 1 台 iPhone 11 + 桌面真实 LAN 1V1 自动注入联调（`~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`），以及 1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动 4V4 LAN（`~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`，不是 8 台物理设备）。
- **本地弱网代理**：接入固定延迟/抖动/丢包/重复包 UDP 代理回归，证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`；仅本机回环，不代表真机弱网。
- **门禁与设备归档**：阶段 4 完整门禁日志 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`；iPhone 11 恢复安装 Release QA 配置包并保留 LAN Debug QA 归档；历史 `apps/native-smoke` 已移出仓库并仅保留本机归档。

### 2026-12-17（项目治理与状态收口）

- 新建 `docs/STATUS.md` 作为当前基线、主要包 SHA、设备安装状态、自动/人工证据与未完成项的唯一事实源；README 仅保留摘要与入口。
- 记录项目负责人 2026-12-17 人工反馈：Android/iOS 退出确认弹窗及确认后进程退出正常，iOS 系统手势退出并重开正常；明确其来源不是 Codex 自动测试，且不外推到 iOS Release 隐藏“退出 App”按钮或其它包。
- 落地“小而准”的测试策略：任务自带针对性测试包（相关单测 + 受影响集成 + 最多一次相关 Smoke），不默认跑 `tools/ci.sh --full`；真机只安排在里程碑/平台变更节点，功能批次结束只更新 STATUS 与 PROJECT_LOG 摘要。
- 文档三层治理：现行规范保留；新建 `docs/testing/NETWORK_AND_BACKEND.md` 合并旧联机/后端文档；旧验收、历史环境/日志/构建说明与旧宿主文档移入 `docs/archive/`，并建立 `docs/archive/INDEX.md`。
- 设备收尾：Android 两台设备确认当前安装包与 LAN 归档哈希一致，清理残留 Warfire 进程（最终连接状态见 `docs/STATUS.md` §3）；iPhone 11 fresh uninstall 后恢复安装归档 Release QA IPA `0dae65cc…` 并冷启动到正常大厅，证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261217/EVIDENCE.md`。
- 最新三真机 + 5 本机 UI 4V4 尝试（`~/.warfire/smoke/p2p3-4v4-three-devices-20261216-final/`）无最终 `EVIDENCE.md`、未通过；attempt-5 到达 8 人房间并进入 Battle，但未完成三台物理设备命令确认/重连/退出校验。该项降级为已知待办/可选验收，不阻塞后续功能开发。
- 重建 `docs/INDEX.md` 与 `docs/archive/INDEX.md`，新增 `docs/art/UI_UX_DESIGN_SYSTEM.md` 与 `docs/art/AUDIO_GUIDELINES.md`，合并联机/后端说明为 `docs/testing/NETWORK_AND_BACKEND.md`，补 `tools/check_docs_links.py` / `tools/verify_sha256sums.py` 并同步 `SHA256SUMS.txt`。
- 本轮仅修改文档、流程、状态与校验辅助；不修改产品代码、内容包、Catalog Hash、`simulation_version`、网络协议、阈值或构建预设。验证：`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=75 links=246`；`tools/build_ui_font_subset.py --check` → `FONT CHECK PASSED`（586 chars / 146264 bytes）；`tools/validate_content_templates.py` → `SCHEMA VALIDATION PASSED`（22 schemas / 16 templates / 5 negative cases）；`git diff --check` 通过；`verify_sha256sums.py` → `SHA256SUMS_OK files=484 tracked-coverage=complete`。

### 2026-12-17（UI/UX 体验升级 Sprint）

- **阶段 1 共享 UI 主题与组件层**：新增 `game/godot/scripts/ui/ui_tokens.gd`、`ui_theme.gd`、`ui_components.gd`、`ui_icon.gd` 与 `run_ui_theme_tests.gd`；统一色彩/字号/间距/圆角/触控/动效 Token，提供 primary/secondary/ghost/danger/toggle/icon 按钮、面板/卡片/Tab/徽章/输入框/进度条/弹窗/Toast/Tooltip 与命名矢量图标，Boot 主题改为复用共享主题。字体子集收集扩展至 `.tscn`，字体导入关闭系统回退。验证：UI Theme 236、Lobby 71、Online Lobby 168、Safe Area 9、User Settings 5、Release QA Gate 12 项通过；日志位于 `~/.warfire/smoke/ui-ux-sprint-20261217/logs/stage1-*.log`。
- **阶段 2 主大厅重构**：新增原创程序化 2:1 伪等距营地/烽火台氛围背景 `boot_backdrop.gd` 与三档难度卡片 `difficulty_card.gd`；Boot 增加右上游客资料/设置入口、设置占位弹窗、模式说明、清晰的主要操作层级与紧凑横屏布局（1280×720 / 960×540 截图验证），保持离线单人默认、精确退出确认文案、平台退出策略与难度持久化。测试：UI Theme 245、Lobby 97、Online Lobby 172 等通过；证据 `~/.warfire/smoke/ui-ux-sprint-20261217/stage2-boot-1280x720.png`、`stage2-boot-960x540.png`、`stage2-boot-settings-1280x720.png`、`stage2-boot-exit-confirm-1280x720.png`。
- **阶段 3 联机大厅与房间视觉交互重构**：OnlineLobby 改为顶部“房间列表 / 创建房间 / 我的战绩”分段导航；房间卡加入程序化地图预览、模式/状态/人数徽章与加入主按钮；创建房间改为居中单页卡片并保留地图容量/席位禁用联动；房间页改为双方队伍列、成员就绪徽章与固定底部操作栏（离开弱化）；资料/战绩改为双栏布局并补充模式与时长展示。验证：Online Lobby 187、Lobby 97、UI Theme 247 等通过；1280×720 与 960×540 六类桌面截图归档 `~/.warfire/smoke/ui-ux-sprint-20261217/stage3-online-*.png`。
- **阶段 4 战斗 HUD、上下文操作栏与回放界面重构**：Battle HUD 改为图标资源条、紧凑联机状态徽章、状态 Toast 与共享主题；小地图移至左下并加入折叠控制、警报标记和点击语义保持；选择面板卡式化并加入 HP 条、实体图标与编队按钮，操作栏新增“空闲农民/空闲部队”纯表现选择；准备/暂停/结算/重连/致命错误层统一卡片化；Replay 改为统一顶栏/底栏、倍速控制、检查点刻度尺、检查点标签与只读小地图，并修复尾端重新播放不推进问题。验证：Battle Integration 109、Battle Network Lifecycle 60、Input Gesture 62、Replay UI 17、Replay Playback 15 等通过；截图归档 `~/.warfire/smoke/ui-ux-sprint-20261217/stage4-*.png`（1280×720 / 960×540）。
- **阶段 5 第二批基础能力**：补齐统一原创内联矢量图标清单 `game/godot/assets/icons/ui_icon_manifest.json`；新增 `game/godot/scripts/audio/audio_manager.gd`（Master/Music/SFX/Ambient 总线、音量/静音持久化、后台恢复、播放器清理与 27 个事件 ID）及 `game/godot/assets/audio/AUDIO_MANIFEST.json`，并在 Boot/Battle/Replay 生命周期接入；新增状态 Toast 淡入与资源 HUD 变化高亮。验证：Audio Manager 60、UI Theme 247、Lobby 97、Online Lobby 187、Battle Integration 109、Battle Network Lifecycle 60、Replay UI 17、Replay Playback 15 通过；未提交外部音频资产，待补授权音频见音频规范。
- **阶段 6 集中验证与交付收口**：最终 `tools/ci.sh` 快速门禁通过（日志 `~/.warfire/smoke/ui-ux-sprint-20261217/logs/final-ci-quick.log`），覆盖 Lobby/OnlineLobby/Battle Integration/Battle Network Lifecycle/Replay/Input Gesture/Safe Area/User Settings/Release QA Gate 等；生成 36 张 1280×720 与 960×540 桌面窗口截图并归档至 `~/.warfire/smoke/ui-ux-sprint-20261217/`，证据说明见同目录 `EVIDENCE.md`。字体 `--check`、文档链接、`SHA256SUMS` 与 `git diff --check` 均通过；本轮按约定未执行 `tools/ci.sh --full`、真机/多设备矩阵或真实手指验收。

### 2026-12-17（视觉与交互体验提升·下一批）

- **阶段 1 用户 UI 修正**：移除 Battle 准备层第二套可选 AI 难度按钮，改为只读展示大厅持久化难度；大厅 `mode_label`/`mode_hint_label` 与版本号重复文案收敛为各一处。Battle HUD 重排为左上小地图、右侧资源/时间横条、右上操作按钮、左下紧凑选择/编队面板、底部操作栏；小地图折叠、960×540 紧凑布局与 1280×720 主战斗均通过截图和自动化验证。验证：Lobby 106、Battle Integration 127、Battle Network Lifecycle 62、UI Theme 247、Safe Area 9、Input Gesture 62、Release QA Gate 12、User Settings 5 通过；截图与日志位于 `~/.warfire/smoke/ui-ux-next-20261217/stage1-*` 与 `logs/stage1-*.log`。
- **阶段 2 音频闭环与设置面板**：修复 Boot/Battle/Replay 无条件解除 Master 静音的 bug，统一 `apply_settings()` 与 `set_backgrounded()` 的 Music/Ambient 暂停/恢复及持久静音；AudioManager 新增 12 个 SFX + 4 个循环播放器的共享池、事件冷却/并发限制与缺失资源安全 no-op。Boot 设置面板替换占位弹窗，提供主音量/音乐/音效/环境滑杆、总静音、降低界面动效和 Low/Medium/High 画质档位并即时持久化。新增 `tools/generate_ui_audio_assets.py`、28 个项目原创程序化 WAV、29 个事件映射及 `AUDIO_LICENSES.json`；Boot/OnlineLobby/Battle/Replay 关键交互与权威事件已接入事件播放。验证：Audio Manager 511、Lobby 137、Online Lobby 187、Battle Integration 127、Battle Network Lifecycle 62、Replay UI 19、Replay Playback 15、UI Theme 250、User Settings 5、Safe Area 9、Release QA Gate 12、Input Gesture 62 通过；设置面板截图归档 `stage2-1280x720/stage2-boot-settings.png` 与 `stage2-960x540/stage2-boot-settings.png`。
- **阶段 3 战斗操作卡组化与微动效**：新增 `game/godot/scripts/ui/action_drawer.gd` 与 `ui_effects.gd`；Battle 底部保留可横向滚动主操作和固定上下文入口，农民打开建筑卡片抽屉（成本/时代/禁用原因），生产建筑打开生产/队列/科技/时代/集结点分组卡片，部队打开常用指令/编队 1–4/快捷卡片，关闭或返回保持地图与选择不变。按钮按压、设置/抽屉/联机 Tab 淡入、Toast、资源变化与选择反馈接入 `reduce_motion` 开关。验证：UI Theme 261、Battle Integration 146、Lobby 137、Online Lobby 187、Battle Network Lifecycle 62、Safe Area 9、Input Gesture 62、Release QA Gate 12、User Settings 5、Replay UI 19、Audio Manager 511 通过；截图归档 `stage3-1280x720/` 与 `stage3-960x540/`。
- **阶段 4 美术资产管线与地形/资源垂直切片**：新增 `tools/generate_art_assets.py`、`game/godot/assets/art/source/temperate_terrain_resources.svg`、`export/temperate_terrain_resources.png`、`ART_MANIFEST.json`、`ART_LICENSES.json` 与 `game/godot/scripts/presentation/art_catalog.gd`；`art_profile_version=temperate_v1`，图集 1024×768，含 24 帧。Battlefield 以图集绘制草地/泥土过渡/道路/岩石/浅水岸线及树木/食物/金矿/岩石/耗尽变体，资源按内容 tags 映射，缺失帧回退程序化绘制；地形仍走静态 SubViewport 预渲染，不改变 MapProjection、阻挡、迷雾或小地图语义。验证：Art Pipeline 349、Battle Integration 146、Input Gesture 62、Visibility 61、Replay UI 19、UI Theme 261、Safe Area 9 通过；近/标准/远截图与 `WARFIRE_ART_METRICS`（catalog≈4ms、terrain build≈147ms、≈116 FPS 桌面窗口）归档 `~/.warfire/smoke/ui-ux-next-20261217/stage4-1280x720/` 与 `logs/stage4-*`。
- **阶段 5 建筑/单位精灵与基础 VFX 垂直切片**：图集扩展至 1024×768、48 帧，新增主基地/住房/兵营各 normal/damaged/constructing 三态、农民 idle/move/gather/death、剑士与弓箭手 idle/move/attack/hit/death 以及 `vfx.melee_hit`；建筑/单位按 `visual_profile_id` 映射，锚点为 `[0.5,0.88]`，VFX 锚点为 `[0.5,0.5]`，缺失 visual profile 继续回退程序化绘制。Battlefield 从权威状态/事件驱动单位姿态、建筑受损/在建态、近战命中/远程箭矢/死亡帧、建筑完成/摧毁、科技与升时代脉冲，并保持选择/目标/移动/攻击/建造/集结点标记兼容；`DAMAGE_DEALT` 在表现层由 `target_definition_id` 通过 ContentRegistry 推导 unit/building 类型，修复建筑受损/单位受击反馈分流，不修改模拟事件载荷。low 画质简化地形/资源并将攻击/受击/采集降级到 idle，`reduce_motion` 关闭脉冲扩散、射线高亮和动态受击帧；其他建筑/单位仍为程序化回退。验证：Art Pipeline 681、Battle Integration 150、Input Gesture 62、Visibility 61、Safe Area 9、UI Theme 261、Replay UI 19、Audio Manager 511、Battle Network Lifecycle 62、Release QA Gate 12、Lobby 137、Combat Targeting 17 与最终 `tools/ci.sh` 快速门禁通过；1280×720 与 960×540 的 3 建筑/3 单位、建筑状态、选择/命令、操作抽屉、战斗 VFX、升级截图归档 `~/.warfire/smoke/ui-ux-next-20261217/stage5-*`，日志在 `logs/stage5-*` 与 `logs/final-ci-quick.log`。未运行 `tools/ci.sh --full` 与真机新视觉人工验收。

### 2026-12-17（视觉/音频第二批收口，基线 `7773dc6`）

- **阶段 0 状态纠偏**：按 `~/.warfire/smoke/ui-ux-next-20261217/device-install-20261217/EVIDENCE.md` 与 `device-install-oppo-20261217/EVIDENCE.md` 更新 `docs/STATUS.md`：基线保持 `7773dc6`，补登 `uiux-next-20261217-124000` Android APK 与 `uiux-next-local-20261217-124000` iOS Debug QA IPA 路径/SHA，明确 Xiaomi `e0ca50c3`、OPPO `PFVM10`、iPhone 11 仅完成安装/冷启动确认；iPhone 原 Release QA 已被 Debug QA 替换，Release 隐藏退出按钮策略未在该包验证；Xiaomi `581a52db` 状态未知、不猜测。
- **阶段 1 美术铺量**：图集扩至 2048×1024、101 帧，补齐 tower/stable/siege_workshop 三态与 spearman/light_cavalry/heavy_cavalry/siege_ram 五态；农民/剑士/弓箭手补 `idle`/`move`/`attack` 各 3 帧序列，Manifest 增加 `animation_group_id`/`animation_frame`/`frame_duration_ms`；新增 `vfx.arrow_flight`、`vfx.arrow_hit`、`vfx.building_destroyed`、`vfx.gather_pulse`、`vfx.build_hammer`，保留单帧/程序化回退与 low/`reduce_motion` 降级。全部为项目原创 SVG/PNG，不引入外部未授权素材。验证：Art Pipeline 1776、Battle Integration 165；截图归档 `~/.warfire/smoke/ui-ux-batch2-20261217/stage1-1280x720/` 与 `stage1-960x540/`。
- **阶段 2 音频与设置打磨**：`lobby_music`/`battle_ambient` 延至 16 秒无缝循环；6 个高频事件加入运行时确定性音高/增益变化组（28 个原创 WAV、29 个稳定事件 ID 不变）；Manifest 增加 `warfire_audio_mix_v2`、峰值/响度门槛与无缝边界检查。Boot 设置滑杆改为拖动时实时预览但不写盘，`drag_ended` 或关闭（返回/`ui_cancel`/Android Back）时保存；设置文案明确音量/动效即时生效、画质在进入战斗或回放后生效。Battle/Replay `_exit_tree` 停止共享 ambient 循环。验证：Audio Manager 641、Lobby 141、Battle Integration 165；截图归档 `stage2-1280x720/` 与 `stage2-960x540/`。
- **阶段 3 可读性与体验小修**：地形 tile 改为无缝边界、降低重复渐变并加轻微绘制重叠，格线感明显下降；单位/建筑标签改为先收集后统一绘制，选中/主基地优先、最多 24 个并做确定性矩形避让；未选中且无有效编队时左下选择面板压缩至正常 72 / 紧凑 64 逻辑高度，选中或存在有效编队时恢复并保持 48px 逻辑触控按钮；Battle/Replay 直接销毁时也会收口 ambient 循环。验证：Battle Integration 165、Safe Area 9、UI Theme 261、Replay UI 19、Input Gesture 62、Visibility 61；截图归档 `stage3-1280x720/` 与 `stage3-960x540/`。
- **验证与边界**：最终定向日志与 `tools/ci.sh` 快速门禁归档 `~/.warfire/smoke/ui-ux-batch2-20261217/logs/`（`final-ci-quick.log` → `CI QUICK PASSED`，含双地图 AI smoke），总证据见 `~/.warfire/smoke/ui-ux-batch2-20261217/EVIDENCE.md`；`check_docs_links.py` 通过（75 files / 247 links），字体 `--check` 通过（621 chars / 156696 bytes）。未运行 `tools/ci.sh --full`，未做多真机矩阵，桌面截图不代表真机/人工验收通过；真机扬声器/耳机听感、真实触控与新视觉人工验收仍待项目负责人确认。内容包 0.2.1、Catalog Hash、`simulation_version`、网络协议、P1 阈值、AIProfile、缩放/小地图语义均未修改。
- **提交、构建与真机安装**：本批已提交并推送为 `875c004`（`feat: 完成视觉音频第二批收口并优化战斗可读性`）。从该提交本地构建 Android Debug APK `game/godot/build/android/uiux-batch2-20261217-151235/Warfire.apk`（SHA-256 `a666e087…1678`）与 iOS local-only Debug QA IPA `game/godot/build/ios/uiux-batch2-local-20261217-151235/Warfire.ipa`（SHA-256 `857b240c…496a`）。Xiaomi `e0ca50c3` 已增量安装到新 APK、设备内 base.apk 哈希一致并冷启动到大厅（PID `18657`）；iPhone 11 fresh uninstall 后安装新 Debug QA IPA 并启动到大厅（PID `8461`，PID 与截图见证据）；OPPO `ONUCBAGQTWQGGIJB` 本轮未连接，未安装新包。证据 `~/.warfire/smoke/ui-ux-batch2-20261217/device-install-20261217-151235/EVIDENCE.md`；只确认安装/冷启动，真机人工体验与音频听感仍待项目负责人测试。

### 2026-12-17（视觉/音频第三批·阶段 0：真机无声根因修复）

- **根因**：Android 导出模板在 Boot `_ready` 首次播放大厅循环时，`AudioManager._ensure_pool()` 直接 `SceneTree.root.add_child()` 被根节点“busy setting up children”拒绝，仍将未入树的孤儿节点缓存为静态 `_pool_root`；其下全部 `AudioStreamPlayer.play()` 被引擎拒绝，系统 `AudioTrack` 持续输出全零 PCM。总线/音量/静音/设置文件/28 个导入资源均正常。QOA 与 PCM A/B 在修池前均失败，故保留 QOA，不误判导入格式。
- **修复与诊断**：`_ensure_pool()` 仅复用有效且在树内的池并清理孤儿缓存；首次创建挂到活动调用上下文，下一帧安全 `reparent` 到 `SceneTree.root` 且 `PROCESS_MODE_ALWAYS`；`_load_stream()` 编辑器与导出统一优先 `ResourceLoader`（仅编辑器缺导入时回退原始 WAV）；新增仅 Debug flag 或 `WARFIRE_AUDIO_DIAG=1` 的单行安全日志与 `master_capture` 非零输出探针，不产生每帧日志。Boot 设置新增“当前输出”状态行（正常/已静音/主音量为 0%）与总静音 tooltip，中文文案已重生成字体子集（622 chars）。`tools/verify_exported_audio_resources.py` 与 `audio_export_probe.gd` 已接入 `tools/ci.sh` 快速门禁。
- **验证**：Audio Manager 796、Lobby 144、Battle Integration 165、Replay UI 19、导出 PCK 探针 243 通过；Android `581a52db` 修复后 QOA 大厅/UI 点击 `player_in_tree=true`、`player_playing=true`、主总线 0.35 秒捕获 15360 帧中 15312 非零（峰值 0.0854），系统 `AudioTrackImpl` 从 `[zero]` 转为 `[fine] z:0`（5–25 秒 maxAmplitude 245–255）。证据 `~/.warfire/smoke/task1-audio-silence-20261217/EVIDENCE.md`；人工听感仍按任务约束推迟最终阶段，不写成通过。

### 2026-12-17（ADR-0014 方案 C 决策冻结）

- 项目负责人 2026-12-17 批准 ADR-0014 采用 **方案 C：保留至比赛结束**；方案 A（AI 托管）与方案 B（超时判负/释放席位）未采用。已更新 ADR、STATUS、INDEX、GAME_PROTOCOL、NETWORK_AND_BACKEND、GAMEPLAY_SPEC、README 与测试文档，明确 1800 Tick 宽限内允许鲜票重连、超窗拒绝本人重连但保留席位/单位/建筑/主基地/资源/队列至比赛结束、无 AI 托管/判负/席位释放/中途替补，断线前已接受/已排队命令继续由权威 Simulation 执行、未确认命令不重放，正常胜负/时限结算继续，启动前断线不计入比赛内 90 秒。
- 新增 `game/godot/tests/run_disconnect_policy_tests.gd` 并接入 `tools/ci.sh` 快速门禁，覆盖 1800 Tick 闭区间、超窗拒绝、已连接/未知断线拒绝、断线绑定清理、canonical 实体与玩家主基地/建筑/单位保留、比赛仍 `RUNNING` 与超窗后实体保留；未修改 `headless_game_server.gd`、Simulation、协议版本、内容包、阈值、回放或任何权威规则代码。证据 `~/.warfire/smoke/task2-adr0014-option-c-20261217/EVIDENCE.md`。


### 2026-12-17（视觉/音频第三批·阶段 2：音频正式化与混音）

- `tools/generate_ui_audio_assets.py` 将 `lobby_music` 与 `battle_ambient` 扩为 32.0 秒（705600 帧 @ 22050 Hz）分层无缝循环：大厅为四段旋律、循环和弦铺底、低音脉冲、木打击与钟声；战斗环境为分层夜风、阵风噪声、远鼓、号角与营火余烬。以整数周期持续层 + 2 秒事件尾音回卷实现首尾连续，最终 PCM 样本差为 24/65；两轨峰值 `-13.98 dBFS`，RMS `-27.82` / `-26.00 dBFS`，无削波。仍为 28 个项目原创 WAV、29 个稳定事件 ID，未引入外部素材。
- `AUDIO_MANIFEST.json` 与 `AUDIO_LICENSES.json` 由生成器更新为 `warfire_audio_mix_v3`：全局 ceiling `-1 dBFS`、SFX 峰值窗口 `-10..-4 dBFS` 且 RMS 不高于 `-8 dBFS`、循环不少于 32 秒且峰值不高于 `-12 dBFS`/RMS 不高于 `-16 dBFS`、`loop_seam_max_sample_delta=128`；每资产记录峰值、RMS、headroom、循环 seam delta 与 SHA-256。
- 确定性运行时音高/增益变化组由 6 组扩至 9 组，新增 `command_attack`、`unit_produced`、`building_placed`，不引入系统随机、模拟或回放依赖。27 个 SFX/UI 事件调用点审计为零缺失，回放 Seek 完成改用既有 `audio.ui.toast`；Boot 设置默认音量（100%/80%/90%/70%）、总静音/降低动效/High、滑杆预览与 `drag_ended`/关闭保存、后台暂停恢复和副标题文案保持既有语义。
- 自动验证：Audio Manager 835、Lobby 144、Battle Integration 165、Replay UI 19、导出 Android PCK 的 `audio_export_probe.gd` 250 checks（28 资产/29 事件/2 条 32 秒循环/`warfire_audio_mix_v3`）通过；源码调用点审计覆盖 29 事件（27 SFX、0 缺失）。1280×720 与 960×540 设置面板截图（使用临时默认值，原本机音频设置已恢复）与日志归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage2/`，总证据见该目录 `EVIDENCE.md`。未运行 `tools/ci.sh --full`；真机扬声器/耳机/蓝牙听感、长循环接缝、高并发战斗混音与后台恢复听感仍待最终阶段人工确认，不写成通过。


### 2026-12-17（视觉/音频第三批·阶段 3：可读性、三档画质性能与整体视觉归档）

- 修复 `WarfireBattlefieldView.layout_entity_labels()`：`priority>=80` 的选中/高优先级标签与普通标签一样执行确定性矩形避让，在 ±3 个行高槽位内寻找不重叠位置，取消强制重叠回退；空间不足时隐藏次要标签而保留首个选中标签可读。1280×720 与 960×540 的 8 个选中剑士、zoom=1.72 簇拥测试均记录 `candidates=13/drawn=11/max=24/overlaps=0`，新增同级簇拥回归断言，未改选择、缩放或小地图语义。
- 复核三档画质与 `reduce_motion` 并补测试：low 地形草地/道路与资源木材/金矿解析简化帧、medium/high 完整帧；食物丛无 low 变体时安全沿用基础帧；关键单位序列 medium/high 为 3 帧、low 单帧待机；建筑 normal/damaged/constructing 在三档均可解析；atlas-backed VFX 仅 medium/high 启用，`reduce_motion=true` 关闭动态扩散、箭矢高亮与动态受击帧。`ArtCatalog`/`BattlefieldView` 增加图集尺寸、8 MiB 未压缩估算、动画重绘上限与 VFX 开关指标；Art Pipeline 1843 checks、Battle Integration 168 checks、Lobby 147 checks 通过。
- 桌面捕获发现并修复 Boot 营地背景 `_draw_flag()` 自交四边形导致的 `Invalid polygon data, triangulation failed` 绘制错误（捕获阶段日志出现 triangulation failed）；旗帜顶点改为简单四边形顺序并抽为 `flag_polygon()`，Lobby 测试用 `Geometry2D.triangulate_polygon` 覆盖 3 个波相位，双分辨率重拍日志均为 0 次该错误。
- 新增 `capture_ui_ux_next.gd` 的 `batch3` 桌面套件，1280×720 与 960×540 各 11 张：Boot 大厅、联机房间列表/4V4 房间/资料战绩、Battle 准备/HUD/单位选择/建造抽屉/高缩放密集标签/结算、Replay；联网画面使用本地可复现 mock 数据与临时默认音频设置，捕获后恢复原本机设置；Battle 截图只为显示完整美术而用测试 helper 清除迷雾，不冒充真机/人工验收。人工目检中文、图标、对比度、安全区、48px 逻辑触控高度、抽屉滚动与 HUD 边界无重叠或截断；字体子集未新增中文文案，仍为 622 chars。
- 桌面性能观测（仅桌面，不替代真机）：`ArtCatalog` 加载 14.32 ms（1280×720）/13.49 ms（960×540），`terrain_build_usec` 102.14/120.08 ms，101 帧 2048×1024 图集未压缩估算 8 MiB，12 个可见动画单位按 100 ms 上限重绘，30 帧 wall-clock 平均 7.50/8.12 ms，静态内存监视 144.34/146.00 MB；未发现需改动玩法或内容数据的明显瓶颈。
- 证据：`~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/EVIDENCE.md` 与总证据 `~/.warfire/smoke/ui-ux-third-batch-20261217/EVIDENCE.md`；日志/截图/指标 JSON 归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/`。未运行 `tools/ci.sh --full`、未做多真机矩阵或真实手指验收；最终手动真机视觉/触控/性能清单保留在总证据中，内容包、Catalog Hash、`simulation_version`、协议、阈值、AIProfile 与缩放/小地图语义不变。

### 2026-12-18（视觉/音频第三批·阶段 1：全量正式美术资产补齐与第三批收口）

- **口径澄清**：`69d2eca` 已交付视觉/音频第三批阶段 0（Android 真机无声根因修复）、ADR-0014 方案 C、阶段 2（32 秒音频正式化/mix v3）与阶段 3（同级标签避让、Boot 旗帜修复、三档画质/性能与 22 张截图）；上一轮任务清单漏列阶段 1，因此 `69d2eca` 不包含本阶段，不改写历史提交。本轮补齐阶段 1 后，视觉/音频第三批阶段 0、1、2、3 完整收口。
- **全量正式美术资产**：延续项目原创程序化矢量/轻写实卡通管线（`tools/generate_art_assets.py` → SVG → PNG 图集 → `ART_MANIFEST.json`/`ART_LICENSES.json`/`ArtCatalog`），`temperate_v1` 图集扩至 **2048×2048、16×16 槽位、173 帧**（PNG SHA-256 `f682916f357202e38c4daee3976efd6e77fae660f53018700935212f4b7e92d4`）；全部帧经槽位边界检查无越界/不重叠，无外部未授权素材。生成器新增 128px 槽位裁剪与矢量主体哈希，防止伪多帧和边缘溢出。
- **单位、建筑与动画覆盖**：6 座建筑均具备 `normal`/`damaged`/`constructing` 三态（18 帧）；7 个单位（villager/swordsman/archer/spearman/light_cavalry/heavy_cavalry/siege_ram）均具备 `idle`/`move`/`attack` 各 3 帧、`hit`/`death` 各 2 帧，农民另有 `gather` 3 帧，共 **36 个动画组 / 94 帧**。Manifest 记录 `animation_group_id`、`animation_frame`、`frame_duration_ms`（idle 380 / move 150 / attack 120 / gather 220 / hit 140 / death 260 ms），同组保持锚点/缩放/visual profile 一致且逐帧主体哈希不同；Battlefield 死亡反馈携带两帧序列，low 仍回退单帧，`reduce_motion` 固定首帧。
- **地图表现、资源与 VFX**：当前 28 帧地形覆盖两套主题（按 `decoration_seed % 2` 选择，十字路暖色与大战前线青绿草地主题区分），每套含草地 a/b/c、泥土过渡、道路、岩石、浅水、岸线及 low 简化帧；木材/食物/金矿各 normal/depleted/low 共 9 帧，另有 5 装饰帧、4 自然岩石帧；资源耗尽与 LOD 统一经 `ArtCatalog` 解析。VFX 扩至 15 帧：保留原 7 帧并新增 `vfx.command_move`、`vfx.command_attack`、`vfx.attack_move`、`vfx.repair_spark`、`vfx.building_completed`、`vfx.age_researched`、`vfx.tech_researched`、`vfx.unit_died`，由 Battlefield 命令/权威事件/建造/采集状态驱动，保持 attack/death/pulse 列表上限 32/24/16、镜头裁剪与 low/`reduce_motion` 降级，不新增每单位粒子节点或 Shader。
- **图集接入与测试**：`ArtCatalog` 增加两主题地形与装饰映射、资源 low/depleted LOD 解析及 2048×2048 尺寸/16 MiB 未压缩估算；`BattlefieldView` 接入主题地形、命令/脉冲/死亡 VFX 与 build hammer；`capture_ui_ux_next.gd` 新增 `batch3-stage1` 套件，以间隔屏幕网格输出双地图全建筑/三态/全单位/采集/VFX 图。定向验证：Art Pipeline 3932、Battle Integration 243、Lobby 147、UI Theme 261、Safe Area 9、Input Gesture 62、Replay UI 19 checks 通过；生成器重跑 173 帧/哈希一致；1280×720 与 960×540 各 22 张桌面截图及日志归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/`（`EVIDENCE.md`、`artifacts.json`、分分辨率 `screenshots.sha256`）。桌面捕获观测 173 帧/2048×2048 图集加载约 21.9–22.8 ms、地形预构建约 153.7–184.3 ms，仅作桌面观测，不替代真机性能。最终 `tools/ci.sh` 快速门禁日志末尾 `CI QUICK PASSED`（含双地图 AI smoke、内容包/字体/导出 PCK 等；未运行 `--full`），日志 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/logs/final-ci-quick.log`。
- **冻结边界与未完成项**：内容包保持 `0.2.1`、Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`、`simulation_version=0.1.3`、网络协议、P1 阈值、AIProfile、缩放/小地图语义不变；未修改地图逻辑数据、阻挡、视野、权威模拟或回放，未运行 `tools/ci.sh --full`，未做真机/多设备矩阵，未重打 APK/IPA。当前 §2/§3 所列设备安装仍为阶段 2/3 既有包，不含阶段 1 新资产；真机像素密度、动画观感、VFX 并发性能与真实手指体验留最终阶段人工验收。阶段 0 Android 诊断包（`581a52db`）的 flag 已移除，诊断包不替代正式交付包；当前正式包安装未复查则不猜测。
- **文档与收口**：更新 `docs/STATUS.md`、`docs/art/ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md`、`ASSET_SPECIFICATION.md`、`ANIMATION_GUIDELINES.md`、`VFX_GUIDELINES.md`、`UI_UX_DESIGN_SYSTEM.md`、总证据与 `SHA256SUMS.txt`；阶段 1 代码提交为 `a02d463973f99837ad8183c222cfd044126abc15`（已推送）；其后以紧随 docs 提交将 `STATUS.md` §1 当前代码基线更新为该代码提交哈希，删除含糊的“随本轮提交”表述，并在最终收紧工作区后确认 `main == origin/main`、`SHA256SUMS.txt` 与文档校验一致。

### 2026-12-18（iOS 真机无声修复：Playback 音频会话与诊断文件）

- **现象与排查**：Android 真机音乐/音效正常；iPhone 11 上阶段 1 local-only Debug QA 听不到声音。先验证 iOS `Warfire.pck` 的 28 个音频资源/29 个事件可在 Godot 运行时加载（`AUDIO_EXPORT_PROBE_PASSED checks=250`）；再以显式 `WARFIRE_AUDIO_DIAG=1` 临时诊断构建在 iPhone 上运行，将安全 JSONL 写入 `user://warfire_audio_diag.jsonl` 后通过 `devicectl device copy from` 取回。修复前诊断确认 `driver=CoreAudio`、`mix_rate=48000`、四路总线未静音、大厅音乐 `playing=true`、播放位置推进、主总线 15316/15360 帧非零（峰值 `0.12435`），同时 `ios_session_category=0`（Ambient）。由此排除了资源缺失、QOA 解码、播放池未入树与总线静音；旧包的 iOS Ambient 会话在硬件 Ring/Silent 开关下会被系统静音，因此将修复目标定位于切换到 Playback 会话。
- **修复**：`game/godot/project.godot` 新增 `[audio] general/ios/session_category=3`（Godot 枚举 `Playback`）与 `general/ios/mix_with_others=false`，让游戏按媒体音量播放且不因静音开关无声；`game/godot/scripts/audio/audio_manager.gd` 的显式诊断增加安全 JSONL 文件输出（仅 `WARFIRE_AUDIO_DIAG=1` 或 Debug flag 启用，不写 Token/密钥/个人信息），并补充 `os`、`mix_rate`、`output_latency_ms`、`ios_session_category`、`ios_mix_with_others`、`stream_cache_count`、`variation_group_count` 字段；测试重置同步清理诊断文件状态。
- **回归与真机结果**：`run_audio_manager_tests.gd` 842 checks（含 Playback 会话设置、不混音与会话诊断 JSONL 断言）、`run_lobby_tests.gd` 147 checks、`tools/ci.sh` 快速门禁 `CI QUICK PASSED`（日志 `~/.warfire/smoke/ios-audio-nosound-20261218/logs/final-ci-quick.log`，未运行 `--full`）通过。从当前代码重新构建 local-only Debug QA IPA（SHA-256 `90647834fb3ddaf720328f4a7a2774b1f81992ac3928267c17fc7d6e0ea2cb72`），fresh uninstall 后安装到 iPhone 11 并正常启动；修复后诊断确认 `ios_session_category=3`、`CoreAudio` 48000 Hz、主总线捕获 16339/16384 帧非零（峰值 `0.20480`）。
- **边界与证据**：本轮未修改 28 个原创音频资产/29 个事件 ID/32 秒循环/混音校准、内容包 0.2.1、Catalog Hash、`simulation_version`、网络协议、AIProfile、阈值或权威模拟/回放；主观扬声器/耳机听感仍以项目负责人真机体验为准，自动捕获不替代人工确认。Android 端保持阶段 1 APK（`uiux-third-batch1-20261218-005702`，SHA-256 `24695bc6d4b558d3a4c43c59222d305d1f5495718c6b8bb1de2ef7375d0e0fd8`）；证据 `~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md` 与 `~/.warfire/smoke/device-install-third-batch-20261218-005702/EVIDENCE.md`。代码提交为 `0369aa87827779a92a21312ec803272aa37c8438`（已推送）；紧随 docs 提交更新 `docs/STATUS.md` §1 当前代码基线并确认 `main == origin/main`。不把 iOS Debug QA 包称作正式发布包。

## 3. 关键决策与 ADR 索引

| ADR | 主题 | 当前状态/摘要 |
|---|---|---|
| ADR-0005 | 核心玩法基线 | 已批准；标准发展战、资源/时代/队伍/胜负基线 |
| ADR-0008 | PostgreSQL 版本基线 | 已批准；首版 16.15，长期支持 16–18 |
| ADR-0009 | 权威可见性与 TeamObservation | 已批准；距离视野、队伍共享与观察边界 |
| ADR-0010 | 科技树定义 | 已批准；单根、时代节点、前置校验与内容驱动 |
| ADR-0011 | iOS Engine-resident 宿主语义 | 已被 ADR-0013 取代（历史记录） |
| ADR-0012 | 四时代经济预算 | P1/0.2.1 过渡与 Legacy 数值批准；目标双资源/3V3/非竞技统计见 ADR-0016/0017/0023 |
| ADR-0013 | Godot 完整客户端 App | 已批准；移除 uni-app x/UTS/HBuilderX/DCloud 宿主链 |
| ADR-0014 | 断线宽限期后托管、判负与席位处理 | 方案 C 继续有效；4V4 背景部分被 ADR-0016 替代，20 Tick/1800 由 ADR-0015 限定为 P1 过渡参数 |
| ADR-0015 | Java 目标服务端与 P1 Godot Headless 过渡 | 已批准：TARGET Java 21/Netty/纯 Java Simulation Core/30 Tick/15 Hz/WSS/Protobuf；P1 临时保留 Godot Headless/ENet/20 Tick；P1 后迁移 |
| ADR-0016 | 3V3 正式标准与 4V4 Legacy | 已批准：3V3（6 人）正式标准、600 人口总设计基线、800 实体仅压力档；旧 4V4/8 人保留 Legacy 回归 |
| ADR-0017 | 食物/黄金双资源与规则集隔离 | 已批准：仅食物/黄金、农田永久停用、传统市场兑换 Legacy、主城贸易马车仅队友主城且参数 UNSET；0.2.1 冻结 Legacy |
| ADR-0018 | 20 文明分波与古埃及 P1 | 已批准：P1 古埃及单文明单地图；P1 后四大核心文明、再分波 20 文明；civ.warfire 保留 Legacy |
| ADR-0019 | 2.5D Blender 美术主线 | 已批准：正交 Yaw45/Elev30、128×64、128–160px、8 方向、局部队色 Mask、P0 门禁；旧矢量 Legacy/回退 |
| ADR-0020 | 平面地图与新地图 Schema | 已批准：六档尺寸、无高低/悬崖/坡道、统一倍率/通行、双资源生态、隐蔽权威规则；旧地图 Legacy |
| ADR-0021 | 离线地图编辑器与合法性 | 已批准：先离线编辑器、基础合法性不强制公平评分；上传/审核/推荐/UGC 服务 DEFERRED |
| ADR-0022 | 离线资源分包与在线更新延后 | 已批准：离线包/Manifest/SHA-256/版本锁/回滚；在线下载/热更新/公网更新服务器 DEFERRED |
| ADR-0023 | 功能/确定性/经济账本与非竞技统计 | 已批准：不建文明/3V3 阵容胜率/强度统计/胜率门禁；保留功能/DPS/账本/确定性/性能/安全测试 |
| ADR-0024 | 文档权威、状态与冲突归档治理 | 已批准：AGENTS/ADR/A/B/C/P00–P15/Schema/STATUS/archive 权威关系与 TARGET/CURRENT/TRANSITIONAL/LEGACY/UNSET/DEFERRED/SUPERSEDED |

完整 ADR 见 [docs/adr/INDEX.md](adr/INDEX.md)；历史记录不删除，只在索引标注取代关系。

## 4. 阶段结果与当前风险

- **P1**：单机、四时代、回放与双端 QA 已实现；三档平衡已冻结。P1 完整收官仍因真实手指、raw 双指、小屏“更多”等人工项未勾选。
- **P2/P3**：控制面、联机大厅/房间、Battle 重连、资料/战绩和本机 LAN/弱网验证已有证据；8 台物理设备、Android 真机 LAN 最新状态、真机弱网矩阵仍未验收。
- **P4**：本地回放播放/倍速/Seek 已实现；跨版本兼容运行时、Keyframe Index、远程回放 OSS 下载、观战 UI/分发尚未实现。当前限制与回放兼容规则保留在 `docs/testing/REGRESSION_TESTS.md` 与 `docs/STATUS.md`。
- **ADR-0014（已批准，方案 C）**：1800 Tick 仅作为重连认证窗口；超窗后拒绝本人重连，但席位/实体/队列保留至比赛结束；不启用 AI 托管、判负、席位释放或中途替补；未修改权威规则代码，仅冻结决策、同步文档与回归断言。
- **发布**：正式 Android applicationId / iOS Bundle ID、Distribution 签名、商店配置与正式发布包均未开始。

更详细的当前证据、人工反馈、设备状态和已知降级项统一见 `docs/STATUS.md`。

## 5. 证书与签名记录

- iOS Bundle ID：`com.warfire.game`；Team：`TKHFWTT3L9`；Profile：`WarfireGame_Development_iPhone11`（UUID `bc54b8df-19e6-447e-bfec-cd7832854311`）；当前有效开发身份：`Apple Development: changdian wang (YH3Y4HRKHM)`。
- Android 当前独立 App 包名：`com.warfire.game`（开发调试标识）；Godot Debug 构建使用 Godot 本地 debug keystore（`~/Library/Application Support/Godot/keystores/debug.keystore`），不是 `~/.android/debug.keystore`。
- 旧 `com.warfire.mobile` / 交接 `test.keystore` 仅属于 ADR-0013 前的自定义基座历史，详见归档构建说明。
- 公钥 `.cer`、Development Profile、CSR 可在项目负责人授权下入库；p12、keystore、私钥及其密码禁止提交 Git，只存本机安全存储。

## 6. 相关文档

- [docs/STATUS.md](STATUS.md)
- [docs/ENVIRONMENT.md](ENVIRONMENT.md)
- [docs/BUILD_SIGNING.md](BUILD_SIGNING.md)
- [docs/INDEX.md](INDEX.md)
- [docs/testing/QUALITY_GATES.md](testing/QUALITY_GATES.md)
- [docs/testing/REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)
- [docs/testing/NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)
- [docs/archive/INDEX.md](archive/INDEX.md)
- [Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md](../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md)
