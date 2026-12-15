# 版本变更记录

> **架构修订（2026-12-15，ADR-0013）：** v1.4 原始客户端方案中的 uni-app x 外壳已移除；当前产品改为 Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）。本文件以下内容作为历史变更记录保留。

## v1.4 修订 — 2026-12-12

- 业务数据库基线由 PostgreSQL 18.7 调整为 **PostgreSQL 16.15**，建议长期维护范围为 **16、17、18 的受支持小版本**；跨主版本升级需 ADR、迁移演练和回归测试。详见 `docs/adr/0008-postgresql-version-baseline.md` 和蓝图 §1.1。

## v1.4 — 2026-12-12

### 保留

完整保留 v1.3 的系统架构、uni-app x + Godot + Spring Boot 组合、Godot Headless 服务端权威模拟、4V4、观战/回放、地图逻辑与视觉分离、Warfire Studio、WCP/PCK、文明插件化、内容哈希和发布门禁。

### 新增/明确

1. 新增 `docs/gameplay/GAMEPLAY_SPEC.md`，将首发玩法收敛为标准发展战，定义经济、时代、建筑、兵种角色、自动索敌、指令规则、队伍关系、主基地胜负、地图公平和垂直切片。
2. 新增 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`，统一横屏、单选、显式框选、镜头平移/缩放、建造、生产、编队、小地图和输入状态机。
3. 新增 `game/godot/schemas/v1/`，提供 Draft 2020-12 机器可执行 Schema，覆盖 common/map/unit/building/civilization/ability/effect/technology/content-pack/content-catalog。
4. 统一稳定 ID 规则：类型前缀后允许一个或多个语义段；统一 Target Selector scope 枚举，修正 `OWNER_UNIT` 模板拼写。
5. 强化回放确定性：规范化 WorldState Hash、固定检查点、首次分歧 Tick/字段定位。
6. 强化多单位移动：Formation Slot、确定性占位预约、动态障碍 Navigation Revision、卡住重寻路与固定测试夹具。
7. 补充比赛内容锁定数据库迁移字段和 `match_content_pack` 清单表，使数据库、Content Catalog 与 Replay Header 使用同一快照合同。
8. 明确网络安全增强、复杂反作弊、运营商业化、排位/赛季和玩家 Mod 后置，不作为当前核心玩法/垂直切片阻断项。

### 重要说明

- 3 名初始农民只是首轮原型样例；资源初值、单位/建筑数值、时代成本、人口、时限和触控布局均需经垂直切片/模拟/真机测试冻结。
- 《指尖帝国》仅作为通用 RTS 循环与移动操作研究参考，不复制其受保护资产、地图、UI、专有内容或具体数值。
- 本版本提供规范和 Schema，不代表游戏机制、编辑器或自动化流水线已完成实现。
