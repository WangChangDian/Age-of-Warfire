# ADR 索引

> 状态以 ADR 头部与本索引为准；`TARGET` 不代表已实现，`LEGACY`/`SUPERSEDED` 不删除，只用于追溯或回归。当前事实以 [docs/STATUS.md](../STATUS.md) 为准。

| ADR | 主题 | 状态/生效范围 |
|---|---|---|
| [0001](0001-visual-direction.md) | 视觉方向 | 已批准；高层视觉原则保留，2.5D 正式管线见 ADR-0019 |
| [0002](0002-map-data-separation.md) | 地图逻辑与表现分离 | 已批准并有效 |
| [0004](0004-content-delivery-and-security.md) | 内容交付与安全边界 | 已批准并有效；离线分包澄清见 ADR-0022，在线禁止边界不变 |
| [0005](0005-core-gameplay-baseline.md) | 核心玩法基线 | 历史 P1 基线；目标人数/资源规则由 ADR-0016/0017/0018 限定，冲突部分 SUPERSEDED |
| [0006](0006-mobile-rts-input-model.md) | 移动端输入模型 | 已批准并有效；C6 核心按钮常驻未确认，见 UNSET_REGISTER |
| [0007](0007-machine-readable-schema-and-determinism.md) | 机器可读 Schema 与确定性 | 已批准；目标测试/确定性口径见 ADR-0023 |
| [0008](0008-postgresql-version-baseline.md) | PostgreSQL 版本基线 | 已批准并有效 |
| [0009](0009-visibility-team-observation.md) | 权威可见性与 TeamObservation | 已批准；新版地图隐蔽规则由 ADR-0020 补充，细则 UNSET |
| [0010](0010-technology-tree-definition.md) | 科技树定义 | 已批准并有效 |
| [0011](0011-ios-engine-resident-host.md) | iOS Engine-resident 宿主语义 | 已被 ADR-0013 取代（历史记录） |
| [0012](0012-four-age-economy-budget.md) | 四时代经济预算 | P1/0.2.1 过渡与 Legacy 数值批准；目标双资源/3V3 见 ADR-0016/0017/0023 |
| [0013](0013-godot-complete-client.md) | Godot 完整客户端 App | 已批准并有效；Godot 4.8 当前客户端 |
| [0014](0014-disconnect-timeout-policy.md) | 断线宽限期后的托管/判负/席位处理 | 方案 C 继续有效；4V4 背景部分被 ADR-0016 替代，20 Tick/1800 由 ADR-0015 限定为 P1 过渡 |
| [0015](0015-server-target-and-p1-transition.md) | Java 目标服务端与 P1 Godot Headless 过渡 | 已批准（TARGET/TRANSITIONAL） |
| [0016](0016-3v3-standard-and-4v4-legacy.md) | 3V3 正式标准、600 人口/800 实体与 4V4 Legacy | 已批准（TARGET/LEGACY） |
| [0017](0017-dual-resource-economy-and-ruleset-isolation.md) | 食物/黄金双资源、农田停用、贸易马车与规则集隔离 | 已批准（TARGET/LEGACY） |
| [0018](0018-civilization-rollout-and-egypt-p1.md) | 20 文明分波与古埃及 P1 | 已批准（TARGET） |
| [0019](0019-2p5d-blender-art-pipeline.md) | 2.5D Blender 正式美术与 P0 门禁 | 已批准（TARGET/LEGACY FALLBACK） |
| [0020](0020-planar-map-and-v2-map-baseline.md) | 平面地图、六档尺寸、新地图 Schema 与生态 | 已批准（TARGET/LEGACY） |
| [0021](0021-offline-map-editor-and-validation.md) | 离线地图编辑器、基础合法性与上传延后 | 已批准（TARGET/DEFERRED） |
| [0022](0022-offline-content-packs-and-version-locking.md) | 离线资源分包、版本锁定与在线更新延后 | 已批准（TARGET/DEFERRED） |
| [0023](0023-testing-determinism-and-non-competitive-analytics.md) | 功能/确定性/经济账本与禁用竞技胜率统计 | 已批准（TARGET） |
| [0024](0024-document-authority-and-status-governance.md) | 文档权威、状态体系、冲突与归档治理 | 已批准（GOVERNANCE） |
| [0026](0026-player-in-game-map-editor-and-ugc-review.md) | 玩家游戏内地图编辑、上传与管理员审批共享 | 已批准方向（TARGET / DEFERRED） |
| [0028](0028-lightweight-warfire-asset-studio.md) | 轻量化 Warfire Asset Studio V1.0（Tauri 2/Vue 3/TS/Three.js + 本地 FastAPI/WS/SQLite；交接包开发） | 已批准（ACTIVE，P0-P6） |
