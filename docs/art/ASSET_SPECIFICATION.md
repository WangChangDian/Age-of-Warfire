# ASSET_SPECIFICATION：游戏资产规格

**级别：MUST**  
**适用范围：地形 Tile、单位、建筑、植被、道具、图标、动画帧、音频和 VFX 贴图。**

## 1. 命名与 ID

- 文件名使用小写 `snake_case`，不得使用空格、中文或无意义序号。
- 内容 ID 使用稳定命名空间：`asset.forest.pine_tree_01`、`unit.china.archer`、`building.rome.barracks`。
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
- `art_profile_version`：`temperate_v1`；图集 2048×1024、16×8 个 128×128 槽位、当前 101 帧，地形源帧 128×64，建筑/单位/资源帧 128×128，逻辑格 32×16，显示缩放由 `display_scale` 明确记录。
- 每个资产帧记录稳定 `asset_id`、`source_group_id`、`frame`（图集矩形）、`render_anchor`、`ground_anchor_px`、`display_scale`、`source_type`、作者、`license_id`、`source_sha256`/`sha256`（hash_scope=atlas_png）与 `lod`（low/medium/high）。运行时由 `ArtCatalog` 按角色/内容标签解析，缺失时回退既有程序化绘制。
- 当前 101 帧集：6 座建筑（主基地/住房/兵营/箭塔/马厩/攻城工坊）各 `normal`/`damaged`/`constructing` 三态（18 帧）；7 个单位各 5 个状态帧（其余 6 个单位使用 `idle`/`move`/`attack`/`hit`/`death`，农民使用 `idle`/`move`/`attack`/`gather`/`death`，共 35 帧）；农民/剑士/弓箭手的 `idle`/`move`/`attack` 各追加 2 个替代帧，形成 9 组 3 帧时间序列（+18 帧，合计 53 个单位帧）；另有 10 地形帧、8 资源帧、3 装饰帧、2 自然物帧与 7 个 VFX 帧（`resource.gather.spark`、`vfx.melee_hit`、`vfx.arrow_flight`、`vfx.arrow_hit`、`vfx.building_destroyed`、`vfx.gather_pulse`、`vfx.build_hammer`）。
- 建筑/单位 `render_anchor=[0.5,0.88]`，VFX `render_anchor=[0.5,0.5]`；`display_scale` 按建筑 0.40–0.54、单位 0.52、VFX 0.46 记录。关键单位序列帧在 manifest 写入 `animation_group_id`、`animation_frame`（0..2）与 `frame_duration_ms`（idle 380 / move 150 / attack 120 ms），同组保持锚点、缩放和 visual profile 一致。表现层按 `visual_profile_id` 与权威状态/事件选帧，不读取未观察状态，也不把表现计时写回 Simulation；未知 visual profile 继续走程序化回退。
- 质量降级：地形草地/道路、木材树、金矿等已有 low 简化帧；单位在 low 画质下按单帧/待机回退，`reduce_motion` 由表现层关闭动态扩散/高亮路径。非关键单位与部分状态仍为单帧，不声称全部单位状态均已逐帧动画化；后续扩展序列必须沿用 `animation_group_id`/`animation_frame`/`frame_duration_ms` 字段并新增测试。

## 3. 图像与尺寸

- 使用透明背景的单位、建筑、树木、图标应保持正确 Alpha 边缘，不得有明显白边/黑边。
- 地形 tile 遵循项目锁定的 2:1 菱形格；其源像素密度以通过验收的 art profile 为准。
- 大型建筑和树木允许多格覆盖；Definition 必须记录落地点、视觉包围盒和逻辑占地。
- 单位 Sprite 必须记录逻辑脚底锚点；建筑记录占地锚点/入口锚点；特效记录发射/附着锚点。
- 图集需记录帧矩形、帧顺序、方向、动画名称；逐帧动画还必须记录帧时长，禁止依赖文件名排序猜测动画。当前阶段 5 为单帧状态精灵，状态切换由权威状态/事件驱动，不依赖逐帧时间轴。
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

## 9. 2026-12-17 视觉/音频第三批阶段 3 实施记录（非规范）

- 图集资产保持 2048×1024、101 帧、原创 SVG/PNG 与现有授权记录不变；`ArtCatalog` 新增 `atlas_dimensions()` 与 `atlas_uncompressed_bytes_estimate()`，桌面与测试可报告 2048×1024 RGBA 未压缩估算 8 MiB，不把该估算等同于实际 GPU 压缩纹理占用。
- 三档画质矩阵已补测试：low 地形的草地/道路和资源的木材/金矿解析到简化帧，medium/high 解析到完整帧；食物丛无 low 变体时沿用有效基础帧；建筑 normal/damaged/constructing 在 low/medium/high 均能解析；关键单位序列在 low 为单帧、medium/high 为 3 帧。未知 visual profile 仍回退程序化绘制，不新增外部素材或内容字段。
- 桌面 1280×720 / 960×540 图集加载观测为 14.32 / 13.49 ms，地形纹理预构建 102.14 / 120.08 ms；详见 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/EVIDENCE.md`。该观测仅用于桌面回归，不替代 Android/iOS 像素密度、内存和真机性能验收。
