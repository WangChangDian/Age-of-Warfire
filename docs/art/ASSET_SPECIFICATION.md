# ASSET_SPECIFICATION：游戏资产规格

> **M0 状态（2026-12-21，TARGET / LEGACY）：** TARGET 正式资产遵循 ADR-0019 的 2.5D Blender 预渲染、8 方向、脚底锚点、128×64 地砖与局部 Team Color Mask；AI 概念图/展示图不是运行时正式资产。旧程序化矢量 `temperate_v1` 为 LEGACY/Development Fallback。逻辑 ID 使用 [ID_NAMING](../烽火纪元美术与架构/audit/ID_NAMING.md) 的小写点分规范；文件名 `snake_case` 不等于逻辑 ID，旧 ID 不全局替换。


**级别：MUST**
**适用范围：地形 Tile、单位、建筑、植被、道具、图标、动画帧、音频和 VFX 贴图。**

## 1. 命名与 ID

- 文件名使用小写 `snake_case`，不得使用空格、中文或无意义序号。
- 内容 ID 使用稳定命名空间：`asset.forest.pine_tree_01`、`unit.egypt.villager`、`building.egypt.town_center`、`unit.han.crossbowman`。
- ID 不得由文件路径、翻译文案或数组序号推导；删除的 ID 不得重新赋给其他含义。
- 多语言文本使用 `name_key`/`description_key`，不把展示文案写成逻辑 ID。

## 2. 目录建议

```text
assets/
├── terrain/{biome_id}/
├── vegetation/{biome_id}/
├── rocks/{biome_id}/
├── buildings/{civilization_id}/
├── units/{civilization_id}/
├── resources/{resource_id}/
├── icons/{category}/
├── spritesheets/{category}/
├── audio/{category}/
└── source/{approved_source_id}/
```

正式源资产与引擎导入产物分开管理。生成的 `.godot/` 缓存不得提交为源内容。目录可以按项目增长调整，但稳定 ID 和 manifest 引用不得因此改变。

当前原创美术管线落地为：

```text
game/godot/assets/art/
├── source/                          # 原创 SVG 源（含 .gdignore，不参与引擎导入）
├── export/                          # 导出的 PNG 图集与 .import
├── ART_MANIFEST.json                # art_profile_version、帧矩形、锚点、LOD、哈希与授权字段
└── ART_LICENSES.json                # 项目原创许可与资产-图集哈希映射
```

- 生成脚本：`tools/generate_art_assets.py`（依赖本机 `rsvg-convert`；所有几何均由脚本原创生成，无外部图片）。
- `art_profile_version`：`temperate_v1`；当前生产图集 2048×2048、16×16 个 128×128 槽位（256 槽、173 帧使用），地形源帧 128×64，建筑/单位/资源帧 128×128，逻辑格 32×16，显示缩放由 `display_scale` 明确记录。
- 每个资产帧记录稳定 `asset_id`、`source_group_id`、`frame`（图集矩形）、`render_anchor`、`ground_anchor_px`、`display_scale`、`source_type`、作者、`license_id`、`source_sha256`/`sha256`（hash_scope=atlas_png）与 `lod`（low/medium/high）。运行时由 `ArtCatalog` 按角色/内容标签解析，缺失时回退既有程序化绘制。
- 当前 173 帧集：6 座建筑（主基地/住房/兵营/箭塔/马厩/攻城工坊）各 `normal`/`damaged`/`constructing` 三态（18 帧）；7 个单位（villager/swordsman/archer/spearman/light_cavalry/heavy_cavalry/siege_ram）均具备 `idle`/`move`/`attack` 各 3 帧、`hit`/`death` 各 2 帧，农民另有 `gather` 3 帧（94 帧，36 个动画组）；两套地形主题各含草地 a/b/c 与 low、泥土过渡、道路、岩石、浅水、岸线及 low 帧（28 帧）；木材/食物/金矿各 `normal`/`depleted`/`low`（9 帧）；5 个装饰帧与 4 个自然岩石帧；15 个 VFX 帧（7 个既有帧与 8 个命令/修复/建成/升时代/科技/死亡反馈帧）。
- 建筑/资源 `render_anchor=[0.5,0.88]`，单位 `render_anchor=[0.5,0.88]`，VFX `render_anchor=[0.5,0.5]`，地形 `render_anchor=[0.5,0.5]`；`display_scale` 按建筑 0.40–0.55、单位 0.52–0.64、资源 0.56–0.68、地形 0.25、装饰 0.34–0.46、自然物 0.58–0.72 与 VFX 0.38–1.0 记录。动画帧在 manifest 写入 `animation_group_id`、`animation_frame` 与 `frame_duration_ms`（`idle` 380 / `move` 150 / `attack` 120 / `gather` 220 / `hit` 140 / `death` 260 ms），同组保持锚点、缩放和 visual profile 一致，且不同帧具有不同的矢量主体哈希。表现层按 `visual_profile_id` 与权威状态/事件选帧，不读取未观察状态，也不把表现计时写回 Simulation；未知 visual profile 继续走程序化回退。
- 质量降级：两套地形的草地/过渡/道路/岩石/浅水/岸线及三种资源的 normal 帧均具备 low 简化帧；单位在 low 画质下按单帧待机回退，medium/high 播放正式序列（3 帧循环或 2 帧受击/死亡），`reduce_motion` 固定首帧并由表现层关闭动态扩散/高亮路径。当前 7 个单位均具备正式序列，不再使用“仅关键单位有序列、其余永久单帧”的旧阶段描述；后续扩展仍须沿用 `animation_group_id`/`animation_frame`/`frame_duration_ms` 字段并新增测试。

## 3. 图像与尺寸

- 使用透明背景的单位、建筑、树木、图标应保持正确 Alpha 边缘，不得有明显白边/黑边。
- 地形 tile 遵循项目锁定的 2:1 菱形格；其源像素密度以通过验收的 art profile 为准。
- 大型建筑和树木允许多格覆盖；Definition 必须记录落地点、视觉包围盒和逻辑占地。
- 单位 Sprite 必须记录逻辑脚底锚点；建筑记录占地锚点/入口锚点；特效记录发射/附着锚点。
- 图集需记录帧矩形、帧顺序、方向、动画名称；逐帧动画还必须记录 `animation_group_id`、`animation_frame` 与 `frame_duration_ms`，禁止依赖文件名排序猜测动画。当前单位序列由权威状态/事件触发，表现计时不写回 Simulation，回放保持确定性。
- 目标平台纹理尺寸应控制在项目设备预算内；超过批准尺寸需说明 mip/分辨率/分片策略。

## 4. 锚点与逻辑碰撞

每个可交互对象区分：
- `render_anchor`：屏幕绘制锚点。
- `ground_anchor`：物体落地位置。
- `footprint`：建筑或物件占用的逻辑网格。
- `collision_profile_id`：单位/实体碰撞配置。
- `occlusion_profile_id`：遮挡和前后景表现配置。

美术透明像素的宽高、阴影和树冠不得自动成为逻辑碰撞。碰撞与占地必须显式定义并可通过 Debug Overlay 检查。

## 5. 可接受源文件类型

内容包源资产白名单由 `CONTENT_PACK_SPEC.md` 控制。默认考虑 PNG/WebP 等已审核图片格式、WAV/OGG 等音频、JSON/受控二进制网格数据。任何引擎脚本、动态库、任意场景文件或可执行资源不得随普通内容包进入发行链路。

## 6. 导入与压缩

- 导入设置通过项目集中配置和版本控制，不允许开发机私自设置导致 Android/iOS 导入差异。
- 纹理过滤、压缩模式、Mipmaps、Repeat、Lossless 等属性按资产类型定义 Preset。
- Pixel-perfect 不是项目默认目标；轻写实手绘资产优先保持缩放平滑，但需避免过度模糊。
- 移动平台最终纹理格式必须通过真机检查颜色、Alpha、内存和加载耗时。
- 重复使用的公共资产放在公共内容包/核心资产库；文明包不得私自复制公共资产造成重复内存占用。

## 7. 资产来源与授权

每个正式资产必须记录 `source_type`（自制/委托/已授权购买/兼容许可开源等）、作者/供应方、来源 URI 或内部工单、许可证/授权范围、修改记录和可商用状态。来源未知、许可不清或只允许个人使用的资产不得进入发行包。

## 8. 检查清单

- [ ] 稳定 ID 和命名正确。
- [ ] 锚点/碰撞/占地元数据齐全。
- [ ] 尺寸、透明边缘和图集定义正确。
- [ ] Android/iOS 导入结果一致。
- [ ] 视觉符合 ART_DIRECTION。
- [ ] 动画引用完整。
- [ ] 文件类型属于白名单。
- [ ] 版权来源与授权字段完整。
- [ ] 哈希生成成功。

## 9. 2026-12-17 视觉/音频第三批阶段 3 实施记录（历史基线，101 帧，非规范）

> 以下为阶段 3 当时的 2048×1024/101 帧历史基线；当前 2048×2048/173 帧正式资产状态以 §10 为准。

- 图集资产保持 2048×1024、101 帧、原创 SVG/PNG 与现有授权记录不变；`ArtCatalog` 新增 `atlas_dimensions()` 与 `atlas_uncompressed_bytes_estimate()`，桌面与测试可报告 2048×1024 RGBA 未压缩估算 8 MiB，不把该估算等同于实际 GPU 压缩纹理占用。
- 三档画质矩阵已补测试：low 地形的草地/道路和资源的木材/金矿解析到简化帧，medium/high 解析到完整帧；食物丛无 low 变体时沿用有效基础帧；建筑 normal/damaged/constructing 在 low/medium/high 均能解析；关键单位序列在 low 为单帧、medium/high 为 3 帧。未知 visual profile 仍回退程序化绘制，不新增外部素材或内容字段。
- 桌面 1280×720 / 960×540 图集加载观测为 14.32 / 13.49 ms，地形纹理预构建 102.14 / 120.08 ms；详见 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/EVIDENCE.md`。该观测仅用于桌面回归，不替代 Android/iOS 像素密度、内存和真机性能验收。

## 10. 2026-12-18 视觉/音频第三批阶段 1 全量正式资产实施记录（非规范）

- 原创程序化 `temperate_v1` 图集扩至 2048×2048、16×16 槽位（总 256 槽、使用 173 帧），PNG SHA-256 为 `f682916f357202e38c4daee3976efd6e77fae660f53018700935212f4b7e92d4`；每槽内容经像素边缘检查未触碰 128px 边界，帧矩形不越界、不重叠，全部资产仍为项目原创 SVG/PNG 且登记于 `ART_MANIFEST.json`/`ART_LICENSES.json`，不引入外部未经授权素材。
- 覆盖率：6 建筑三态 18 帧；7 单位 36 个动画组共 94 帧（每个单位 `idle`/`move`/`attack` 各 3 帧、`hit`/`death` 各 2 帧，农民额外 `gather` 3 帧）；两套主题地形 28 帧；木材/食物/金矿各 normal/depleted/low 共 9 帧；装饰 5 帧、自然岩石 4 帧、关键 VFX 15 帧。旧 `2048×1024/101 帧` 仅作为阶段 3 历史基线保留。
- 地图表现按 `decoration_seed % 2` 选用两套主题（不按地图 ID 写死），覆盖草地变体、泥土过渡、道路、岩石、浅水、岸线、资源耗尽、natural/decor 与 low 简化；资源耗尽与 LOD 解析统一经 `ArtCatalog`，未修改地图逻辑数据、阻挡、视野或内容包 0.2.1。
- 自动验证：Art Pipeline 3932 checks（含 173 帧、36 动画组、两地图角色/LOD/资源覆盖、槽位边界与哈希）、Battle Integration 243 checks；1280×720 与 960×540 各 22 张阶段 1 截图与日志归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/`。桌面捕获与自动测试不代表 Android/iOS 真机像素密度、动画观感或性能验收。
