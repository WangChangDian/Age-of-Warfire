# 烽火纪元 v1.4 最终实施规范包

**版本：v1.4 | 基准日期：2026-12-12 | 用途：提交给研发同事与 Codex 作为实施依据**

> **架构修订（2026-12-15，ADR-0013）：** 当前客户端为 Godot 4.8 完整 App（Boot 大厅 + Battle + Replay）；原 uni-app x 外壳、UTS、HBuilderX、DCloud 云/离线打包和 Engine-resident 宿主链已移除。本文以下 uni-app x/GodotRuntime 表述仅作为 v1.4 历史规范记录，当前入口以 `README.md`、`AGENTS.md` 和 `docs/INDEX.md` 为准。

## 1. 交付定位

本包以用户提供的 v1.3 ZIP 为底稿升级，保留 v1.3 的技术架构、视觉规范、地图逻辑/表现分离、Warfire Studio、WCP/PCK 内容交付、文明插件化和质量门禁。v1.4 的主要新增是首发玩法合同、移动端触控合同、机器可执行 JSON Schema，以及更明确的确定性回放和多单位移动验收。

它是**规范和实施验收基线**，不表示相关游戏功能、Warfire Studio 或 CI 门禁已经实现。

## 2. 核心入口

- `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`：总体技术蓝图和关键产品规则。
- `AGENTS.md`：仓库根目录项目宪法；每一个 Codex 任务必须读取。
- `docs/INDEX.md`：按任务查找必读规范。
- `docs/gameplay/GAMEPLAY_SPEC.md`：首发标准发展战玩法规则。
- `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`：移动端触控操作规范。
- `game/godot/schemas/v1/`：正式机器可执行 JSON Schema Draft 2020-12，包含基础 Definition 和常用玩法 Profile。
- `docs/adr/0005`–`0013`：玩法、移动操作、Schema/确定性、PostgreSQL 版本基线、可见性/科技树/宿主历史决策、预算与 Godot 完整客户端决策。

## 3. 推荐仓库整合方式

将本包根目录 `AGENTS.md` 放到代码仓库根目录；将蓝图放入 `docs/architecture/`（或项目确定的架构文档位置）；合并整个 `docs/`；将 `game/godot/schemas/v1/` 放入对应 Godot 项目的 Schema 目录。若移动蓝图文件路径，更新 AGENTS.md 和 docs/INDEX.md 的相对路径。

`archive/` 仅作追溯，不作为当前实现依据。当前规则以 v1.4 文件为准。

## 4. v1.4 已确定与可调参数

### 已确定的首发设计基线

- 唯一首发主模式：标准发展战；支持 1V1–4V4 人数相等的两队房间，4V4 为核心目标。
- 核心循环：农民经济、建造、时代/科技、兵种生产、战术指挥和团队协同。
- 首轮资源类型：食物、木材、黄金；数据 ID 分别为 `resource.food`、`resource.wood`、`resource.gold`。
- 四个数据驱动时代阶段：`age.1`–`age.4`。
- 主要胜利条件：摧毁敌方所有主基地；时限结算按玩法规范执行。
- 游戏内横屏；统一输入状态机；显式框选模式。
- 正式 Schema 采用 JSON Schema Draft 2020-12；Schema 是编辑器/CLI/Loader/CI 的共同合同。

### 仍需通过垂直切片和平衡测试冻结的数值

初始资源数量、初始农民数量、采集速率、成本、生产时间、攻击/护甲倍率、人口上限、各时代升级成本/时间、地图尺寸、最大单位规模、比赛时限、触控布局/缩放边界和设备性能阈值。它们必须由 Definition/Profile 配置并记录测试依据，不得由 Codex 私自决定为永久值。

## 5. 安全和后置范围

完整网络传输加密、密钥轮换、客户端反作弊 SDK、高级反作弊分析、DDoS、防护运营平台、排位/赛季、商业化和玩家 Mod 不属于 v1.4 核心开发阻断项。现有服务端权威、连接票据、服务器命令校验、私网数据库/Agent、禁止客户端伪造权威状态和禁止内容包携带可执行代码等基础边界仍然有效。完整公网发行安全审查必须在正式公开发行前另行通过。

## 6. 建议落实顺序

1. 产品玩法与移动端操作规则定稿；同时准备 Schema 和测试夹具。
2. **Godot 完整 App 双端导出与设备验证（P0，ADR-0013）**：独立 Android/iOS 构建、签名、大厅停留、进入 Battle、比赛内退出返回大厅、前后台/音频及大厅退出 App 验证通过后，再扩展正式内容。
3. JSON Schema + Validator + 模板正/负向测试落地。
4. 关键 Tick 状态 Hash、回放校验及多单位寻路/占位/局部避让 PoC。
5. 第一张完整地图与最小文明/兵种集，完成可从开局发展到胜负的 1V1 垂直切片。
6. Warfire Studio M0/M1：Schema/Validator 面板 + Map Studio MVP。
7. 在单机闭环和移动端集成稳定后，扩展观战、回放、多人 4V4 和其余创作编辑器。

## 7. 对同事/Codex 的执行要求

每项任务先读取 AGENTS.md 和 `docs/INDEX.md` 指定的规范；实施前列出影响文件、复用的 Definition/命令、Schema 变更和验收用例；实施后报告真实执行的测试与未执行的真机验证。不得将“文档已规定”描述为“功能已完成”。

## 8. 归档

- `archive/Fenghuo_Jiyuan_Technical_Blueprint_v1.2_original.md`：用户原始 v1.2。
- `archive/Warfire_Blueprint_v1.3_source.zip`：本次升级使用的原始 v1.3 压缩包。
