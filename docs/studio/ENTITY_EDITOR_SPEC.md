# ENTITY_EDITOR_SPEC：文明、单位、建筑与资源编辑器

> **M0 状态（2026-12-21，TARGET / LEGACY）：** 通用文明/单位/建筑/资源/科技编辑器目标保持不变；旧 0.2.1/旧 Schema 为 LEGACY。TARGET 不建设文明/3V3 阵容胜率统计、强度排行或兵种互补评分；自动仿真器只作功能/DPS/经济账本/确定性/性能/漏洞测试的 Simulation Test Harness（ADR-0023）。目标 ID 采用小写点分命名空间，旧 `CIV_*`/`cNN_*` 仅迁移审阅键。

**级别：MUST**

## 1. 目标

通过同一套通用 Definition 编辑新增文明、单位、建筑、资源点和科技；普通新内容不得要求修改 World、Entity、Economy、Combat 或 Backend 专属业务代码。

## 2. 编辑器子视图

- Civilization：文明名称/描述键、起始 Profile、单位阵容、建筑阵容、科技树、被动技能和表现资料。
- Unit：标签、成本、生命、攻击 Profile、移动 Profile、视野、碰撞 Profile、动画/视觉 Profile。
- Building：标签、成本、生命、占地 Footprint、建造 Tick、生产队列、科技队列、入口/落点和视觉 Profile。
- Resource：资源类型、初始数量、采集速率/规则引用、交互站位、视觉状态和耗尽表现。
- Technology：前置科技、成本、研究 Tick、Effects、UI 图标和本地化。

## 3. 表单约定

- 所有字段显示单位、合法范围、默认值来源和 Schema 说明。
- 倍率显示“乘数”并给出人类可读换算，例如 `1.15 = +15%`。
- 时间字段以 Tick 存储，可同时显示秒数换算；不得保存含混的秒数/帧数。
- 距离字段显示 cell 或 world units，不得只显示“距离”。
- 成本使用整数资源最小单位。
- 资产选择器按稳定 ID 搜索，显示预览但保存 ID，不保存临时文件路径作为规则标识。

## 4. 校验与依赖

保存时校验 ID、成本、Footprint、Profile 引用、动画资源和科技依赖。删除/重命名已有 Definition 前运行反向引用扫描并提示受影响的文明、地图、回放和内容包。

## 5. 平衡预览

可展示属性对比和成本/生产时间概览；不得将未经 Simulation 验证的静态表格当成胜率预测，也不建设文明/3V3 阵容胜率或强度排行。自动仿真仅作 Simulation Test Harness，验证功能/DPS/经济账本/确定性/性能/漏洞并记录版本、Seed 与样本；不得据此做竞技强度评分门禁（ADR-0023）。

## 6. 验收

- [ ] 可使用模板创建新 Unit/Building/Civilization。
- [ ] 定义字段与真实 Schema 一致。
- [ ] 普通新增内容不修改核心业务代码。
- [ ] 视觉资源与逻辑配置分离。
- [ ] 引用扫描能发现删除影响。
- [ ] 变更支持 Undo/Redo 和 Git Diff。
- [ ] Headless 可加载并生成对应实体。
