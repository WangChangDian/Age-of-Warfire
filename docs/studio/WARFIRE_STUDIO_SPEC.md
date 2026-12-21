# WARFIRE_STUDIO_SPEC：烽火创作工坊总体设计

> **M0 状态（2026-12-21，TARGET / LEGACY）：** Warfire Studio 继续作为开发工具链；旧地图/旧内容/Schema 与 0.2.1 为 LEGACY。TARGET 地图编辑器先离线，基础合法性校验不等于强制公平评分/镜像/等资源拒绝，上传/审核/推荐/UGC 服务 DEFERRED（ADR-0021）；新规则集/内容包与离线版本锁定按 ADR-0017/0022，旧 4V4/旧三资源不写入新版正式编辑配置。


**级别：MUST**
**定位：开发团队内部的 Godot 内容生产工具链，不是玩家功能。**

## 1. 产品目标

Warfire Studio 统一完成地图、资产、文明、单位/建筑、技能规则、动画/特效的创建、编辑、预览、验证、影响分析、差异查看和打包。内容创作者不应为了新增普通内容频繁修改核心业务代码；开发者也不应为相同资源重复人工测试。

## 2. 非目标

- 不做玩家端地图编辑器或玩家上传 Mod 平台。
- 不允许内容包执行任意脚本或加载未审核动态代码。
- 不替代 Godot 游戏核心，不复制一套 Simulation、Combat、Economy 或 Pathfinding。
- 不允许编辑器绕过 Schema、Validator、Registry 或发布门禁。
- 首版不做在线协作/云端版本控制；以 Git 和本地工程为内容源。

## 3. 技术架构

```text
Godot Editor (4.8 pinned)
  └── addons/warfire_studio (EditorPlugin / @tool UI)
       ├── Docks & Editors
       ├── Domain Commands (Undo/Redo)
       ├── Preview Adapters
       ├── Impact Analyzer
       └── Reports UI
              │
              ▼
Shared Content Services (runtime/editor/headless shared)
  ├── Definitions & JSON Schema
  ├── ContentValidator
  ├── ContentRegistry
  ├── AssetResolver
  ├── MapProjection / MapData Services
  ├── Rule Registry / Definition Compiler
  └── Pack Manifest / Hash Service
              │
       ┌──────┴────────┐
       ▼               ▼
Godot Preview      Headless Test Runner
       │               │
       └──────┬────────┘
              ▼
       Pack Builder / CI
```

## 4. Godot 插件实现原则

- 使用 Godot 4.8 `EditorPlugin` 作为入口，`@tool` 脚本和普通 `Control` 场景实现编辑器界面。
- `plugin.cfg` 必须注册唯一插件名和主脚本；启用/禁用时正确注册、释放菜单、Dock、快捷键、信号和临时节点。
- Godot 4.8 中若选用标记为 Experimental 的编辑器 API，必须通过 Studio Adapter 隔离并有 Editor Smoke Test；核心数据层不得依赖实验性 API。
- 使用 `EditorInterface`、`EditorResourcePreview`、`EditorUndoRedoManager` 等与版本匹配的 API 时，必须以固定 4.8 文档和真机编辑器验证为准。
- `@tool` 脚本可能修改当前编辑场景树，必须防止释放/替换用户节点造成编辑器崩溃；禁止无保护的批量 `queue_free` 或隐式覆盖。
- 不使用 `EditorScript` 作为批量数据变更的主要入口，因为它不提供完整 Undo/Redo；批处理必须可预览、可撤销、可恢复。

## 5. 模块划分

| 模块 | 职责 | 主要输出 |
|---|---|---|
| Map Studio | 地图画布、地形、装饰、出生、资源、导航和 Debug Overlay | MapDefinition + map assets |
| Asset Studio | 资产导入、图集、锚点、碰撞/占地元数据、授权 | AssetDefinition + media |
| Civilization Studio | 文明阵容、起始经济、科技树和被动能力 | CivilizationDefinition |
| Entity Studio | 单位、建筑、资源和实体参数 | Unit/Building/ResourceDefinition |
| Rule Studio | 白名单规则节点图与参数表单 | Ability/Technology/Effect Definition |
| FX Studio | 动画、VFX Profile、音效和相机反馈绑定 | Visual/VFX Definitions |
| Validation Center | 问题列表、定位、级别、影响分析 | JSON validation report |
| Pack Builder | 版本、差异、哈希、签名和导出 | WCP / PCK build input |

## 6. 共享数据流

- UI 层只管理交互状态，不直接定义规则语义。
- Domain Command 执行编辑操作并输出变更事件。
- Schema/Definition 服务负责反序列化、类型校验和规范化。
- Validator 对编辑内容进行实时轻校验和保存/构建全量校验。
- Preview Adapter 将 Definition 映射为游戏 Presentation 预览，但不得修改权威状态。
- Headless Runner 用真实 Simulation 进行自动化对局/规则测试。
- Registry 只从完整、校验通过的 Catalog 注册；失败的 Pack 不允许部分激活。

## 7. Undo/Redo、保存和崩溃保护

- 所有用户可见的内容编辑都必须提供 Undo/Redo，或明确为不可编辑的只读预览。
- 批量生成/删除前显示 Preview/Diff，并允许取消。
- 自动保存采用临时文件 + 原子替换；写入失败保留原文件。
- 编辑器崩溃后可恢复最后一次安全保存；不宣称恢复未落盘编辑。
- 变更记录包含操作者、时间、内容 ID、旧/新哈希和来源任务（本地元数据，不用于权威比赛规则）。

## 8. 预览模式

- 地图预览：编辑器渲染视图、逻辑 Debug Overlay 和真实游戏运行预览。
- 单位预览：方向、动画、选择/攻击/受击状态和常用缩放。
- 技能预览：使用可控测试目标和场景展示 VFX；权威效果需由 Simulation Test 验证，视觉预览不能作为逻辑验收。
- 文明预览：阵容、科技树、图标和本地化完整度。
- 环境预览：天气/光照/粒子质量档切换。

## 9. 内容权限和发布边界

Studio 编辑器可写项目内容源，但不能绕过 Pack Builder 的白名单。WCP 不包含代码。PCK 只能由可信构建任务生成。比赛启动后内容 Registry 不可变。发布包要有 Content Catalog Hash、版本、签名和测试报告。

## 10. 里程碑

- M0：插件骨架、Schema 读取、Validator 面板、模板创建。
- M1：Map Studio MVP + 地图逻辑 Debug + 导出一张可玩的地图。
- M2：Asset/Entity/Civilization 编辑器与公共资产库。
- M3：Rule Studio 节点编辑器，输出声明式 AbilityDefinition。
- M4：FX Studio 与低/中/高效果预览。
- M5：Impact Analyzer、Headless Test Runner、Pack Builder 和 CI。

不得在 M0 之前同时建设所有 Dock；每个里程碑都必须有端到端可验收结果。

## 11. 完成标准

- 新增内容可由 Studio 创建且通过与 CLI 相同的 Validator。
- 编辑操作可撤销、可保存、可 Git Diff。
- 预览与游戏运行时使用相同 Definition/Renderer Profile。
- Headless 测试使用同一套 Simulation。
- 错误能定位到具体内容 ID、文件与字段。
- 正式包只由 Pack Builder 输出，所有安全/测试门禁可追踪。
