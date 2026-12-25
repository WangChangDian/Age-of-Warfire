# MAP_EDITOR_SPEC：Warfire Studio 地图编辑器

> **M0 状态（2026-12-21，TARGET / LEGACY）：** 现有编辑器/旧地图字段与上传校验描述为 P1/LEGACY 背景；TARGET 新地图编辑器以 [C v1.2](../../烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md) 与 [ADR-0021](../../adr/0021-offline-map-editor-and-validation.md) 为准：先离线编辑、基础合法性校验，不作强制公平评分/镜像/对称/等资源拒绝；上传/审核/推荐/UGC 公网服务 DEFERRED；旧 4V4 公平/对称硬规则不作为新版验收门禁。

**级别：MUST**
**创建/修改地图前必须读取 ART_DIRECTION、MAP_ART_GUIDELINES、MAP_DATA_SPEC、CONTENT_PACK_SPEC。**

## 1. 编辑器布局

- 中央地图 Canvas：支持平移、缩放、网格吸附、框选和逻辑格定位。
- 左侧工具栏：地形、过渡、道路、水体、装饰、资源、出生点、阻挡、选择、橡皮擦。
- 左侧资源面板：按稳定 `asset_id` 查找 Tile、Prop、资源点和预设 Stamp。
- 右侧 Inspector：当前选择对象/图层/生成区域属性。
- 图层面板：可见、锁定、排序、选择和 Debug 开关。
- 底部 Validation/Console：问题列表、寻路测试、资源差异和构建报告。

## 2. 必须实现的工具

| 工具 | 需求 |
|---|---|
| Terrain Brush | 地形绘制、半径、形状、Tile 自动连接 |
| Terrain Blend | 草/土/沙/水岸等边缘过渡 |
| Road/Water Tool | 路径绘制、宽度/边界/桥梁节点 |
| Stamp Brush | 一次放置可复用多资产布局，如林地/村落/石阵 |
| Scatter Tool | 区域聚类、密度、间距、变体、固定 Seed |
| Eraser | 按图层/类型擦除，批量操作可撤销 |
| Selection | 选择、移动、旋转（仅允许方向资产）、缩放变体、复制粘贴 |
| Symmetry | 对称绘制与镜像检查；按地图声明的对称轴工作 |
| Spawn Editor | 玩家、队伍、席位、出生安全区和初始视野 |
| Resource Editor | 资源类型、数量、交互锚点和初始位置 |
| Blocker/Navigation Debug | 通行格、阻挡、成本、A*/可达路径显示 |
| Fog Debug | 出生视野、遮挡和迷雾初始配置检查 |
| Balance Inspector | 两队资源、距离、可达性、路径和关键区比较 |

## 3. 地图操作规则

- 画布点击通过统一 `MapProjection` 转成整数 cell。
- 所有逻辑对象吸附逻辑网格；纯视觉装饰可以有 world offset，但需要记录它的 anchor cell。
- 手绘数据和程序生成数据必须能分别选择/锁定/重置。
- 程序生成器显示种子和预计影响范围；应用前必须可预览，生成后可撤销。
- 编辑器必须保存生成参数和/或烘焙实例，确保重开项目后结果一致。
- 图层锁定后禁止笔刷误改；不可见逻辑层仍参与 Validator。

## 4. 生成工具

至少支持森林/灌木/碎石/草丛等自然装饰预设。生成参数包括 Zone Mask、Seed、Density、Cluster Radius、Min Spacing、Asset Weights、Scale Variation、Edge Falloff、Exclusion Zones。不能仅提供“随机强度”一个模糊滑块。

## 5. 逻辑调试 Overlay

至少支持显示：

- cell 坐标、地图边界和 Chunk 边界；
- 地形 ID、可通行/不可通行格；
- 阻挡格和建筑 Footprint；
- 导航成本、起点到目标路径和不可达区域；
- 玩家出生点、队伍区域、视野/迷雾；
- 资源点、采集站位、资源数量；
- 装饰生成 Zone、Seed 和排除区。

## 6. 测试和导出

地图保存前实时显示错误；导出前运行完整 Map Validator 和 Headless Path Test。导出内容必须符合 `CONTENT_PACK_SPEC`，包括 manifest、文件哈希、版本和资源来源。

## 7. 地图验收用例

- [ ] 画布坐标与游戏点击坐标映射一致。
- [ ] 地形过渡无缺图/错误邻接。
- [ ] 相同 Seed 生成完全一致的装饰实例/数据。
- [ ] 橡皮擦、批量生成、对称操作均可 Undo/Redo。
- [ ] 出生点/资源/建造区域逻辑正确。
- [ ] 可通行性与 Headless PathService 结果一致。
- [ ] 地图平衡报告输出完整。
- [ ] 地图在客户端目标缩放下视觉可读。
- [ ] WCP 校验通过。
