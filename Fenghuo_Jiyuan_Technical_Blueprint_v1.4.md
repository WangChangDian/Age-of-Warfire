# 烽火纪元（Age of Warfire）
## 2D RTS 多人对战游戏技术设计蓝图

**项目名称：** 烽火纪元
**英文名称：** Age of Warfire（工作名）
**项目标识：** warfire
**文档版本：** v1.4（在 v1.3 基础上补充核心玩法、移动端触控、机器可执行 Schema、确定性回放和多单位移动规则）
**基准日期：** 2026-12-12
**状态：** 已确认架构方向，可进入技术验证与后续开发计划编制
**目标平台：** Android、iOS（暂不包含 HarmonyOS）

> **架构修订（2026-12-15，ADR-0013）：** 客户端改为 **Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）**，不再保留 uni-app x 外壳、UTS 桥、HBuilderX/DCloud 打包和 Engine-resident 宿主链。本文相关客户端、目录、运行流程和 P0 集成段落已按 ADR-0013 修订；历史实现仅保留在 Git 与归档文档中。

> **M0 治理状态（2026-12-21，ADR-0024）：** 本蓝图 **不再作为目标架构的唯一基线**，其有效工程合同保留为 P1 过渡/Legacy 参考。文档权威关系为：已批准 ADR > `AGENTS.md` 工程流程 > [A v1.5](docs/烽火纪元美术与架构/01_游戏总体架构与核心系统设计方案_v1.5.md) / [B v1.5](docs/烽火纪元美术与架构/02_20大文明阵营详细设计方案_v1.5.md) / [C v1.2](docs/烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md) 目标设计 > P00–P15 资产规范 > Schema/协议契约 > [docs/STATUS.md](docs/STATUS.md) 当前事实 > archive。
> 本文中 **Godot Headless + Spring Boot 控制面 + ENet/UDP + 20 Tick/s** 标为 `TRANSITIONAL`（P1 临时保留）；**4V4/8 人、旧三资源、旧地图/旧公平规则、旧市场/农田与旧矢量主线** 标为 `LEGACY` 或 `SUPERSEDED`；TARGET 的 Java 21 + Netty + 纯 Java Simulation Core（ECS/DOD、Single Writer）、30 Tick/s、15 Hz 增量快照、WSS/TLS、Protobuf、3V3/600 人口/800 实体、食物/黄金双资源、古埃及 P1、2.5D Blender、新平面地图 Schema 与离线资源分包分别由 [ADR-0015](docs/adr/0015-server-target-and-p1-transition.md)–[ADR-0024](docs/adr/0024-document-authority-and-status-governance.md) 约束。冲突处不得用本蓝图覆盖新 ADR/A/B/C；详细冲突清单见 [CONFLICT_MATRIX.md](docs/烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)。**C6“核心操作按钮常驻/禁止折叠抽屉”未确认，仅为 UNSET，不构成本蓝图的生效规则。**

---

## 0. 文档目的

本文将已确认的技术选择整理为可执行的工程蓝图，供后续开发、代码评审和 Codex 执行使用。本文定义系统边界、模块职责、通信契约、数据模型、构建部署方式、关键技术验证项和验收标准。v1.3 将视觉指导、地图数据、Warfire Studio、内容包交付和自动化质量门禁纳入强制工程规范；v1.4 在此基础上补充首发玩法、移动端操作、机器 Schema、模拟回放和多单位移动合同。配套细则位于 `docs/`，根目录 `AGENTS.md` 是 Codex 必须遵守的项目宪法。

### v1.3 基础与 v1.4 变更摘要

1. 确认视觉方向为 **2D 斜 45°、2:1 菱形网格的伪等距视角，轻写实手绘卡通风格**。视觉细节以垂直切片验收后冻结，不允许各模块自行另立风格。
2. 确认地图由 Godot 制作和预览，地图逻辑数据与表现资源严格分离；地图标准见 `docs/maps/MAP_DATA_SPEC.md`。
3. 新增开发者工具 **Warfire Studio（烽火创作工坊）**，基于 Godot EditorPlugin 扩展，包含地图、资产、文明、实体、规则、特效和打包工具。
4. 新增统一内容包规范、增量构建规则、内容哈希与版本锁定流程；正式版本仍按 v1.2 已确认决策随 App 更新交付，不开放任意可执行内容或用户包热加载。
5. 新增自动内容校验、地图验证、模拟测试、回归测试和性能门禁；内容修改按影响范围选择测试集，但所有发布均通过发布门禁。
6. 新增根目录 `AGENTS.md` 作为项目宪法；新地图任务必须同时遵守 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md`、`MAP_DATA_SPEC.md` 和 `CONTENT_PACK_SPEC.md`。
7. **玩法基线（P1 过渡/Legacy 摘要）：** 新增 `docs/gameplay/GAMEPLAY_SPEC.md`，记录旧 1V1–4V4 房间、农民经济、旧三类首轮资源、四阶段科技、建筑/兵种角色、自动索敌与手动指挥、主基地胜负和首发非目标；TARGET 改为 3V3/600 人口设计基线、食物/黄金双资源与古埃及 P1（ADR-0016/0017/0018）。数值仍由 Profile/Definition 调整，需通过垂直切片冻结。
8. **移动端操作：** 新增 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`，统一横屏、选择/框选、镜头平移缩放、建造放置、生产、编队、小地图和输入状态机。
9. **机器 Schema：** 新增 `game/godot/schemas/v1/` Draft 2020-12 JSON Schema；统一两段或多段命名空间 ID 和 `OWNER_UNITS` 等 Target Selector scope。
10. **模拟与移动：** 强化确定性状态 Hash/回放分歧定位，以及多单位槽位分配、占位预约、动态阻挡和卡住重寻路测试。
11. **比赛内容锁定：** 数据库增加比赛内容快照/内容包清单字段，地图逻辑、表现和根哈希分别保存；玩家参赛记录保存文明版本/哈希。
12. **范围控制：** 网络加密、完整反作弊、运营和商业化不作为 v1.4 开发阻断项，按正式公网发布前的独立安全评审处理；客户端输入仍按不可信数据做基础服务器校验。


### 0.1 项目名称与标识

- **中文名称：** 烽火纪元
- **英文名称：** Age of Warfire（当前工作名）
- **内部项目标识：** `warfire`
- **产品定位：** 面向 Android 与 iOS 的 2D 多人即时战略（RTS）游戏，正式标准为 3V3（6 人）；P1 过渡保留 4V4/8 人 Legacy 回归；观战与战斗回放保留。
- **命名状态：** “烽火纪元”作为本项目内部正式名称使用；对外发行前仍需完成商标、应用商店名称及相关域名的查重。

项目目录、文档和 Codex 任务统一使用“烽火纪元”作为中文项目名称；代码、资源路径和内部服务标识可使用小写 `warfire`。

项目参考《指尖帝国》一类移动端即时战略（RTS）体验：资源采集、基地建设、单位生产、部队指挥和实时对战。只借鉴类型与通用玩法，不复制原作的美术资产、名称、地图、数值配置或受保护表达。

## 1. 已确认的架构决策

| 项目 | 决策 |
|---|---|
| 游戏类型 | 2D 即时战略 RTS |
| 客户端应用框架 | Godot 4.8 完整客户端 App（ADR-0013） |
| 游戏引擎 | Godot 4.x；当前基线建议 Godot 4.8 Stable |
| App 与游戏关系 | Godot 直接承载大厅、设置、战斗和回放；Boot 大厅显式进入 Battle，比赛内退出返回同一 Godot 大厅 |
| 移动平台 | Android、iOS；HarmonyOS 暂不纳入当前范围 |
| 服务端业务框架 | Spring Boot |
| 游戏权威服务器 | **P1 过渡（TRANSITIONAL）**：Godot Dedicated / Headless Server；**TARGET**：Java 21 + Spring Boot 业务 + Netty + 纯 Java Simulation Core（ECS/DOD、Actor/Single Writer），见 ADR-0015。当前未迁移。 |
| 实时网络 | **P1 过渡**：ENet/UDP；**TARGET**：Netty + WebSocket over TLS + Protocol Buffers + 高频字段紧凑编码，见 ADR-0015。服务端权威边界不变。 |
| 最大玩家数 | **TARGET 正式标准**：3V3（6 人、每队 3 人）；1V1/2V2 保留设计空间；协议不硬编码 6 为不可扩展极限，第 7/8 名正式玩家拒绝。**LEGACY**：现有 4V4/8 人实现、地图、测试、LAN 与旧规则包保留回归，不作为新版正式基线（ADR-0016）。 |
| 观战 | 纳入首版架构和首版功能范围 |
| 战斗回放 | 纳入首版架构和首版功能范围 |
| 模拟频率 | **P1 过渡**：20 Tick/s；**TARGET**：30 Tick/s 为初始性能测试基线，最终参数压测后批准（ADR-0015）。 |
| 状态同步 | **P1 过渡**：现有 10 次/s；**TARGET**：15 Hz 增量快照为初始测试基线，最终频率/带宽/承载压测后确定（ADR-0015）。 |
| 业务数据库 | PostgreSQL 16.15 基线；支持 16–18 受支持主版本 |
| 缓存 | Redis |
| 部署环境 | 阿里云 Linux ECS；回放文件建议使用阿里云 OSS |
| 当前排除 | 鸿蒙适配、支付、商城、广告、订阅、公会、赛季商业化等 |
| 视觉基线 | **TARGET**：2.5D Blender 预渲染（正交、Yaw 45°、Elevation 30°、8 方向、128×64 地砖、角色 128–160 px、局部 Team Color Mask）；旧程序化矢量 `temperate_v1` 保留 LEGACY/Development Fallback（ADR-0019）。 |
| 地图制作 | Godot `TileMapLayer`/`TileSet` + 独立地图逻辑数据 + Warfire Studio 地图编辑器 |
| 内容生产工具 | Godot EditorPlugin：Warfire Studio；仅供项目开发，不属于玩家端功能 |
| 内容规范 | JSON + 版本化 Schema + 稳定 ID + Content Registry |
| 内容交付 | **TARGET**：离线资源分包、Manifest、SHA-256/结构/依赖/兼容校验、受控离线切换/回滚与对局版本锁定；在线下载/热更新/公网更新服务器为 **DEFERRED**（ADR-0022/0004）。旧 `core.base 0.2.1` 冻结为 LEGACY。 |
| 自动门禁 | Schema、引用、资产、地图逻辑、确定性模拟、回归和性能检查 |

### 1.1 数据库版本基线

用户原本输入的“PostgreSQL 8.0.30”不是有效的受支持版本：8.0 分支最终版本为 **8.0.26**，且早已停止维护。当前开发环境使用 **PostgreSQL 16.15**，并以此作为首版基线。

建议长期维护范围：**PostgreSQL 16、17、18 的受支持小版本**。生产环境必须在同一主版本内固定具体补丁版本和镜像 digest，定期应用安全补丁；跨主版本升级（例如 16 → 18）必须先完成兼容性验证、数据迁移演练和回滚预案，并记录 ADR。PostgreSQL 19.0 已于 2026-11-19 发布，暂不作为首版基线。

本蓝图不按 PostgreSQL 8.0.30 部署。

### 1.2 Godot 版本策略

Godot 4.8 Stable 于 2026-12-10 发布。项目使用 Godot 4.8 作为完整客户端与服务端基线。仓库固定 Godot Editor、Export Templates 与 Android/iOS 导出产物的同一版本，禁止开发机随意升级。若 4.8 的导出或运行出现阻断问题，可评估回退到仍受支持的 4.7.2，并重新跑完整兼容性测试。

## 2. 产品范围与非目标

### 2.1 首版必须具备

1. 单机/本地测试模式：以标准发展战规则完成地图、农民经济、资源、建筑、时代/科技、基础兵种、移动、采集、建造和战斗闭环；首发规则详见 `docs/gameplay/GAMEPLAY_SPEC.md`。
2. 多人房间：创建、加入、离开、准备、开始；**TARGET 正式标准 3V3（6 人）**，1V1/2V2 保留设计空间；P1 过渡保留旧 1V1–4V4 能力作为 LEGACY 回归，不再把 4V4 作为新版核心目标或发布门禁。
3. 实时对战（TARGET）：Java 权威模拟、3V3/600 人口设计基线、命令验证、状态同步、断线重连和结算；P1 过渡临时保留 Godot Headless/ENet 联机。
4. 观战：观战者只读，不得发送影响对局的操作；支持延迟公开观战和赛后完整观战数据。
5. 回放：服务端记录对局，比赛结束后可查询、下载、播放、暂停、倍速和跳转。
6. 基础 App：登录/游客身份、游戏大厅、房间入口、个人基础资料、战绩入口。
7. 最小可运维能力：日志、指标、健康检查、崩溃记录、回放文件校验和备份。

### 2.2 明确不做

首版不实现支付、虚拟货币售卖、商城、广告、订阅、礼包、公会、赛季通行证、商业化活动、复杂排位/MMR 和死斗变体。排行榜可先保留基础战绩数据结构，但不做复杂段位和赛季经济系统。

玩家面向的地图编辑器、自定义地图、玩家 Mod 平台、单人战役、排位系统和公会作为后续扩展点，不应为了“预留”而在首版实现空壳模块。**Warfire Studio 是开发团队内部的内容生产工具链，不是玩家端地图编辑器或 Mod 平台；它纳入工程建设范围，但不改变首版玩家功能范围。**文明内容仍按附录 A 的内容包架构组织。

## 3. 总体系统架构

```text
┌─────────────────────────────────────────────────────────────┐
│            Godot 完整客户端 App（Android / iOS）              │
│  Boot 大厅 / 设置 / Battle / Replay / 回放列表 / 网络客户端   │
└───────────────┬──────────────────────────────┬───────────────┘
                │ HTTPS（业务控制面）            │ ENet / UDP
                │                              │
                │                    ┌─────────▼─────────┐
                │                    │ Godot Game Server │
                │                    │ Headless / 权威模拟│
                │                    └─────────┬─────────┘
                │                              │ 内部控制面
┌───────────────▼──────────────────────────────▼───────────────┐
│ Spring Boot Backend                                         │
│ Auth / Lobby / Room / Match / Replay Catalog / Profile      │
└─────────────┬──────────────────────┬────────────────────────┘
              │                      │
       ┌──────▼──────┐        ┌───────▼────────┐
       │ PostgreSQL  │        │ Redis          │
       │ 16.15       │        │ 房间/在线/缓存 │
       └─────────────┘        └────────────────┘

              ┌───────────────────────────────────────────────┐
              │ 阿里云 Linux ECS / Game Server Agent          │
              │ 启停 Godot Headless 进程、分配端口、健康检查   │
              └───────────────────────────────────────────────┘

              Godot Replay Recorder ──► 阿里云 OSS
```

### 3.1 职责边界

**Godot Boot/大厅：** 负责启动、AI 难度设置、进入对局、退出 App 和后续客户端业务入口；大厅始终是可交互场景，不暂停 SceneTree，不静音音频。

**Godot 客户端：** 负责大厅、全部游戏内画面、触控、地图相机、单位表现、客户端 UI、预测性视觉反馈、网络连接和回放呈现。它不是权威数据来源。

**Godot Game Server：** 负责唯一可信的比赛状态，包括资源、单位、建筑、指令合法性、移动结果、攻击、伤害、胜负、观战数据和回放记录。

**Spring Boot：** 负责账号、房间生命周期、匹配/房间目录、游戏服务器分配、玩家票据、比赛结果持久化、回放索引与 App 业务 API。不在 Java 中重复实现单位寻路或战斗规则。

**Redis：** 只放短生命周期、高频变化的数据，例如在线状态、房间成员、服务器实例状态、重连窗口和观战延迟队列索引。权威比赛状态不以 Redis 为最终来源。

**PostgreSQL：** 保存账号、资料、房间/比赛元数据、参与者、结果、地图版本和回放资产索引。不要将高频单位坐标逐帧写入关系数据库。

**OSS：** 保存回放文件、地图包和其他大型静态资源。数据库只保存对象键、哈希、大小和状态。

## 4. 关键运行流程

### 4.1 从大厅进入比赛

1. Godot 大厅向 Spring Boot 登录，取得业务访问令牌。
2. 玩家创建房间或加入房间。房间设置 2 个队伍，每队最多 4 个玩家，总玩家上限 8。
3. Spring Boot 请求 Game Server Agent 分配 Godot Headless 实例、UDP 端口和比赛配置。
4. Backend 为玩家签发短时、单房间、单角色连接票据（Join Ticket）。票据包含 `match_id`、`player_id`、`team_id`、`role=PLAYER`、`exp`、`nonce` 和协议版本，不包含长期业务令牌。
5. Godot 客户端在启动 Battle 时取得本地配置，或通过控制面取得连接地址与 Join Ticket，并建立 ENet/UDP 会话。
6. 服务器校验票据、占用席位并发送初始完整快照；未配置联机会话时进入本地 AI 对局。
7. 达到房间开始条件后，服务器确定随机种子、规则版本和地图版本，开始固定 Tick 模拟。
8. 比赛结束时，服务器结算结果、关闭命令入口、完成回放封装并通知 Backend。
9. Battle 退出时停止模拟、音频和网络并返回 Godot Boot 大厅；大厅读取比赛结果和回放索引。

### 4.2 断线重连

玩家断线后保留席位一段可配置时间，建议初始配置为 90 秒。重连使用新签发的短时票据；客户端重新接入后，服务器发送当前权威全量快照和后续增量。重连不应复用旧 UDP 会话密钥或旧 nonce。超出宽限期后由比赛规则决定托管、退出或判负，规则需后续玩法文档确认。

### 4.3 观战流程

观战角色使用 `role=SPECTATOR` 的票据，服务器只开放只读状态流。公开观战建议默认延迟 60 秒，减少实时观战泄露战术的风险；后续可配置为队伍视角、管理员即时观战或赛后完整观战。观战加入时先发送对应时点的完整快照，再发送连续增量，不允许观战端调用玩家命令接口。

## 5. Godot 游戏工程模块设计

### 5.1 模块清单

| 模块 | 核心职责 | 主要输入 | 主要输出 |
|---|---|---|---|
| World | 地图、地形、障碍、资源点、天气、战争迷雾 | 地图配置、世界事件 | 地形查询、可通行信息、可见性 |
| Entity | 农民、士兵、建筑、资源、投射物、生命周期 | 实体定义、生成/销毁事件 | 实体状态、实体 ID 索引 |
| Economy | 采集、消耗、生产、升级、科技和经济规则 | 玩家指令、Tick | 资源余额、生产队列、科技状态 |
| Command | 命令解析、校验、排序、调度 | 网络命令 | 被接受/拒绝的命令及原因 |
| Combat | 攻击范围、冷却、伤害、护甲、克制、技能 | 实体状态、战斗命令 | 伤害事件、死亡事件、战斗日志 |
| AI | 电脑玩家发展、防御、军队调度、进攻 | 当前世界状态 | AI 玩家命令 |
| Network | 房间连接、消息编解码、同步、心跳、重连 | 网络包、游戏事件 | 快照、增量、ACK、断开事件 |
| Presentation | 动画、特效、音效、镜头、游戏内 UI | 实体视图状态、事件 | 纯表现，不回写权威状态 |

### 5.2 目录建议

```text
repo/
├── game/
│   └── godot/
│       ├── project.godot
│       ├── scenes/
│       │   ├── boot/                   # Boot 大厅（启动入口）
│       │   └── game/                   # Battle / Replay
│       ├── scripts/
│       │   ├── core/                   # ID、时钟、配置、事件总线
│       │   ├── world/                  # World 模块
│       │   ├── entity/                 # Entity 模块
│       │   ├── economy/                # Economy 模块
│       │   ├── command/                # Command 模块
│       │   ├── combat/                 # Combat 模块
│       │   ├── ai/                     # AI 模块
│       │   ├── network/                # Network 模块
│       │   ├── presentation/           # Presentation 模块
│       │   ├── simulation/             # 纯逻辑模拟层，客户端/服务端共用
│       │   ├── server/                 # Headless 入口、会话宿主
│       │   └── replay/                 # 录制、索引、播放、Seek
│       ├── data/                       # 兵种、建筑、地图、规则配置
│       ├── assets/                     # 美术/音效资源
│       ├── tests/                      # GUT 或自建测试
│       └── export_presets.cfg
│
├── backend/
│   ├── spring-app/                     # Spring Boot 模块化单体
│   │   └── src/main/java/.../
│   │       ├── auth/
│   │       ├── profile/
│   │       ├── lobby/
│   │       ├── room/
│   │       ├── match/
│   │       ├── replay/
│   │       └── infrastructure/
│   └── game-server-agent/              # 启停/监管 Godot Headless 进程
│
├── contracts/
│   ├── http-openapi.yaml               # REST 合同
│   ├── game-protocol/                  # 网络消息 schema / 版本
│   └── replay-format/                  # 回放文件格式说明
│
├── deploy/
│   ├── docker-compose.yml
│   ├── nginx/
│   ├── postgres/
│   ├── redis/
│   └── scripts/
│
└── docs/
    ├── architecture/
    ├── gameplay/
    ├── protocol/
    └── operations/
```

### 5.3 关键设计原则：模拟与表现分离

Godot 客户端可以用 `Node2D`、`Sprite2D`、`TileMapLayer`、动画树等节点呈现世界；但服务器模拟层不应创建每个士兵对应的完整渲染节点。

建议建立纯逻辑状态结构：`WorldState`、`PlayerState`、`EntityState`、`ResourceState`、`BuildingState`。表现层使用 `entity_id -> Node2D` 的映射，将权威状态映射到画面。

这样同一套 `simulation/` 规则可运行在客户端辅助表现、Headless 服务端和回放播放器中，服务端不承担渲染负担。任何客户端表现状态都不得反向成为服务器权威数据。

### 5.4 类/接口边界建议

| 接口/类 | 责任 | 关键方法建议 |
|---|---|---|
| `GameSession` | 单局生命周期入口 | `start()`, `pause_for_shutdown()`, `finish()` |
| `SimulationRunner` | 固定 Tick 调度 | `step(tick)` |
| `WorldState` | 世界状态容器 | `get_entity(id)`, `query_cells(...)` |
| `EntityStore` | 实体创建、销毁、索引 | `spawn()`, `despawn()`, `get()` |
| `CommandRouter` | 命令路由与权限检查 | `submit(command)`, `validate(command)` |
| `OrderProcessor` | 执行已接受命令 | `apply(command, tick)` |
| `EconomySystem` | 经济系统更新 | `tick_economy(tick)` |
| `CombatSystem` | 攻击与伤害结算 | `resolve_combat(tick)` |
| `PathService` | 路径与移动查询 | `find_path()`, `get_flow_field()` |
| `SnapshotSerializer` | 全量/增量快照 | `encode_full()`, `encode_delta()` |
| `ReplayRecorder` | 记录命令、事件和快照 | `record_command()`, `record_snapshot()` |
| `ReplayPlayer` | 回放加载、播放和跳转 | `load()`, `play()`, `seek(tick)` |

以上是接口职责而非要求 Codex 一次性生成全部实现。先定义依赖方向和数据结构，再逐模块实现。

## 6. 核心模拟与 RTS 规则技术方案

### 6.1 固定 Tick（P1 过渡参数；TARGET 见 ADR-0015）

- **P1 过渡（TRANSITIONAL）**：20 Tick/s，每 Tick 预算 50 ms；**TARGET**：Java 权威模拟初始性能测试基线 30 Tick/s（最终压测后批准，不立即迁移）。
- 客户端渲染独立运行，目标 60 FPS；渲染帧率不得影响服务器游戏规则。
- 服务器每 Tick 处理：命令队列 → 命令合法性/调度 → 移动 → 采集/生产 → 战斗 → 状态事件 → 回放记录。
- 状态快照初始 10Hz；非关键表现数据可更低频或按需同步。
- 服务端使用单调时钟累计时间，避免系统时间调整影响 Tick。

### 6.2 地图坐标

逻辑地图必须与画面投影解耦。逻辑层使用整数网格坐标 `(cell_x, cell_y)`；表现层通过统一 `MapProjection` 映射到屏幕坐标。v1.3 已确定使用斜 45°、2:1 菱形网格伪等距投影；该选择不得改变寻路、占地、碰撞和资源规则的数据模型。

地图资产包含：尺寸、地形层、阻挡层、装饰层、资源出生点、玩家出生区、建筑占地规则、导航成本，以及区分逻辑与表现的 `logical_map_hash`、`presentation_hash` 和完整 `map_root_hash`。

### 6.3 寻路与群体移动

第一版：网格 A*（可用 `AStarGrid2D` 作为原型）+ 服务端占格/通行规则 + 局部避让。对同一批单位的相似目标做路径缓存。

第二阶段：对大规模单位引入 Flow Field/共享路径，降低重复寻路开销；对单位编队提供队形目标点和集结点。不要为每个单位每 Tick 都重新运行 A*。

建筑和资源点的占地、单位碰撞半径、动态阻挡更新必须由逻辑层统一处理。寻路计算结果只能影响移动路径，不得由客户端上传路径作为服务器最终结果。

### 6.4 实体与数据驱动

兵种、建筑、资源和科技定义使用版本化数据文件（初期 JSON/Resource 均可，最终由 Godot `Resource` 或导入后的静态数据统一加载）。以下旧 `resource.wood` 示例仅属于 P1 0.2.1 LEGACY；TARGET 仅允许 `resource.food`/`resource.gold`，木石仅美术材质，禁止把旧木石成本等量换黄金（ADR-0017）。示意：

```json
{
  "unit_id": "archer",
  "max_hp": 80,
  "attack": 12,
  "attack_range_cells": 5,
  "move_speed": 85,
  "attack_cooldown_ticks": 20,
  "cost": { "resource.food": 50, "resource.wood": 25 }
}
```

游戏中的实例 ID 全局唯一且不可复用；客户端仅缓存实体 ID 和展示数据。每个实体至少包含 owner、team、kind、position、health、state、order、created_tick、revision。

### 6.5 命令系统

首批命令类型：`MOVE`、`ATTACK`、`ATTACK_MOVE`、`GATHER`、`BUILD`、`REPAIR`、`STOP`、`PATROL`、`SET_RALLY_POINT`、`TRAIN_UNIT`、`RESEARCH_TECH`、`RETREAT`、`SET_FORMATION`。

命令采用“意图”而非“结果”：玩家发送“攻击某实体”“移动到某网格”“采集某资源”；不允许客户端直接发送单位最终坐标、敌方血量、资源余额或胜负结果。

每个命令必须校验：玩家身份、队伍归属、单位控制权、目标存在性、可达性、资源条件、建筑条件、冷却和频率限制。命令可拒绝，服务器返回 `reason_code`，客户端显示可读提示。

### 6.6 战斗与经济

战斗、采集、生产、科技和胜负判断全部在服务器固定 Tick 中执行。伤害、护甲、兵种克制、攻击距离和攻击冷却从版本化规则配置读取。客户端只表现服务器确认后的事件。

关键数值建议使用整数或量化数值，尤其生命、资源、伤害、Tick、网格位置。若移动使用浮点数，应对关键状态量化，并确保回放模拟版本可复现。随机事件必须由服务端持有的种子随机数生成器驱动，记录 `rng_seed` 和模拟版本。

### 6.7 战争迷雾

战争迷雾的可见性是服务端规则。客户端不能获取未授权的敌方实体完整状态，否则隐藏信息只是视觉遮罩，容易通过网络包作弊。

服务器对每个玩家/队伍生成授权视图：只同步当前可见实体、此前已知的记忆状态和己方完整状态。公开观战可使用全图视角，但应有延迟。回放是否提供全图、单队视角或玩家视角，由回放权限参数控制。

## 7. 实时网络同步设计

### 7.1 网络模型

**状态说明：** 以下 ENet/UDP + Godot Headless 路径为 **P1 过渡/TRANSITIONAL**，不是最终目标。TARGET 采用 Java 21 + Netty + WSS/TLS + Protobuf/紧凑高频编码，30 Tick/s 与 15 Hz 增量快照为初始测试基线（ADR-0015）；P1 不立即迁 Java。当前与目标均坚持 Server Authoritative：Godot 客户端只提交命令意图，Spring Boot 不转发每条单位状态包，大厅通知与实时对局通道分离。

### 7.2 初始网络参数

| 项目 | 初始值/策略 |
|---|---|
| 最大玩家 | P1/LEGACY：8（4V4）；TARGET：3V3（6 人），800 实体仅压力档（ADR-0016） |
| 模拟 Tick | 20/s |
| 状态快照 | 10/s |
| 快照 | 完整快照用于首次加入/重连；平时发送差量 |
| 命令 | 可靠、有序、带客户端序号和服务器 ACK |
| 高频状态 | 不可靠有序，可丢弃旧快照 |
| 事件 | 关键事件可靠发送；可重放事件带事件序号 |
| 心跳 | 可配置，初始 2 秒间隔作为建议值 |
| 重连窗口 | 初始建议 90 秒，可配置 |
| 最大玩家数以外 | 观战连接独立计数，不占 8 个玩家席位 |

实际 Tick、快照间隔和心跳周期必须用不同网络质量（Wi-Fi、4G/5G、高延迟、丢包）压测确定，不将初始参数视为永久常量。

### 7.3 消息通道建议

| 通道 | 传输语义 | 消息示例 |
|---|---|---|
| CONTROL | Reliable | 握手、认证、房间信息、全量快照、重连结果 |
| COMMAND | Reliable | 移动、攻击、采集、建造、生产命令 |
| SNAPSHOT | Unreliable Ordered | 高频状态差量、单位位置和表现状态 |
| EVENT | Reliable | 建筑完成、单位死亡、比赛结束、重要系统事件 |

具体 ENet channel 编号、TransferMode、最大包长和分包策略由协议实现统一管理；不要在不同脚本中散落魔法数字。

### 7.4 统一消息信封

```json
{
  "protocol_version": 1,
  "message_type": "COMMAND",
  "match_id": "uuid",
  "sequence": 105,
  "client_tick_hint": 920,
  "payload": {
    "command_id": "uuid",
    "command_type": "ATTACK",
    "unit_ids": [101, 102, 103],
    "target_entity_id": 5001
  }
}
```

以上 JSON 仅作为逻辑协议示意。正式游戏 UDP 数据建议使用版本化二进制编解码，减少带宽和解析开销；REST/OpenAPI 可继续使用 JSON。每个消息带协议版本、类型、序号、长度和必要的比赛上下文。

### 7.5 核心消息类型

`HELLO`、`AUTH_RESULT`、`PLAYER_JOINED`、`SPECTATOR_JOINED`、`COMMAND`、`COMMAND_ACK`、`COMMAND_REJECTED`、`FULL_SNAPSHOT`、`STATE_DELTA`、`GAME_EVENT`、`PLAYER_STATUS`、`RESYNC_REQUEST`、`RESYNC_RESPONSE`、`PING`、`PONG`、`MATCH_START`、`MATCH_END`、`SPECTATOR_DELAY_INFO`。

### 7.6 观战隔离

观战连接拥有独立角色和独立权限。服务端拒绝任何观战角色的 `COMMAND` 消息。公开观战采用服务器延迟队列，初始延迟建议 60 秒；延迟数据按时间顺序发送，不允许观战端自行请求超前 Tick。比赛结束后可以开放无延迟完整回放。

## 8. 观战与回放系统

### 8.1 不是录屏，而是记录比赛数据

回放不采用手机录屏或视频文件方案。应记录比赛数据，使用户可以切换视角、倍速播放、暂停和跳转。

### 8.2 回放内容

每局回放至少记录：

- `match_id`、开始/结束时间、玩家与队伍列表；
- `game_build_id`、`simulation_version`、`protocol_version`、`ruleset_version`、`content_catalog_hash`；
- 地图 ID、地图版本、`logical_map_hash`、`presentation_hash`、`map_root_hash`；
- 每名玩家的文明 ID、文明内容版本和文明 Pack Hash；
- 规则集版本/哈希、随机种子、Tick Rate；
- 服务端接受的命令日志（带 Tick、玩家、序号）；
- 关键游戏事件；
- 周期性完整世界快照（建议每 15～30 秒一个，后续压测调整）；
- 回放文件版本、分块索引、压缩算法、SHA-256 校验和。

### 8.3 回放文件结构建议

```text
replay_<match_id>.rpl
├── header.json              # 版本、地图哈希、规则哈希、随机种子
├── index.bin                # Tick -> chunk offset / keyframe index
├── chunks/
│   ├── 000000.bin           # 事件与命令段
│   ├── 000001.bin
│   └── ...
└── keyframes/
    ├── 000000.state         # 周期性完整状态快照
    └── ...
```

可将其封装为单文件或对象存储中的多个分块。具体压缩算法通过 `ReplayCodec` 抽象；先实现稳定、可校验的编码，再根据性能选 Zstandard 等压缩方案。

### 8.4 回放播放和跳转

1. 读取 Header 并校验客户端支持的回放格式和模拟版本。
2. 读取目标 Tick 之前最近的 Keyframe。
3. 从该快照恢复世界状态。
4. 按 Tick 顺序重放命令和关键事件，直到目标 Tick。
5. 通过 Godot Presentation 层渲染状态。

回放格式版本与模拟规则版本必须独立管理。改变模拟规则时不能静默改变旧回放的含义。建议按 `simulation_version` 保留兼容策略；对不兼容旧版本，明确提示客户端需要对应回放运行时，不能伪称所有历史版本永久兼容。

### 8.5 回放存储

PostgreSQL 保存回放元数据；阿里云 OSS 保存实际文件。服务端先写临时文件并完成哈希校验，再上传 OSS，上传成功后标记 `READY`。如果 OSS 暂时不可用，保留本地待上传队列并重试，不能因回放上传失败回滚已结束的比赛结果。

## 9. Spring Boot 后端设计

### 9.1 模块划分

首期采用 Spring Boot 模块化单体，避免过早拆微服务。`game-server-agent` 单独进程运行，避免公开 API 服务直接持有任意系统进程管理权限。

| 模块 | 职责 |
|---|---|
| auth | 游客/账号登录、业务 Token、连接票据签发 |
| profile | 昵称、头像、基础资料 |
| lobby | 大厅、在线状态、房间列表推送 |
| room | 房间创建、加入、退出、准备、队伍/席位分配 |
| match | 比赛记录、比赛状态、结果入库 |
| replay | 回放元数据、权限校验、下载签名 URL |
| game-server-agent | 分配端口、启动/停止 Godot Headless、心跳与退出码采集 |
| infrastructure | PostgreSQL、Redis、OSS、日志、配置和鉴权基础设施 |

### 9.2 REST API 初稿

| 方法 | 路径 | 用途 |
|---|---|---|
| POST | `/api/v1/auth/guest` | 创建/登录游客身份（首期测试入口） |
| GET | `/api/v1/profile/me` | 获取个人资料 |
| PATCH | `/api/v1/profile/me` | 修改基础资料 |
| POST | `/api/v1/rooms` | 创建房间 |
| GET | `/api/v1/rooms` | 获取可加入房间列表 |
| GET | `/api/v1/rooms/{roomId}` | 房间详情 |
| POST | `/api/v1/rooms/{roomId}/join` | 加入房间并获取玩家连接票据 |
| POST | `/api/v1/rooms/{roomId}/leave` | 离开房间 |
| POST | `/api/v1/rooms/{roomId}/ready` | 准备状态 |
| POST | `/api/v1/rooms/{roomId}/start` | 房主开始比赛 |
| POST | `/api/v1/matches/{matchId}/spectate` | 申请观战票据 |
| GET | `/api/v1/matches/{matchId}` | 比赛详情与结果 |
| GET | `/api/v1/matches/{matchId}/replay` | 回放元数据和授权下载地址 |
| GET | `/api/v1/players/me/matches` | 我的历史比赛 |

大厅可用 `/ws/lobby` 推送房间成员变化、准备状态、房间关闭和比赛开始等低频业务事件。游戏内单位状态不得通过这个 WebSocket 转发。

### 9.3 游戏服务器控制面

Backend 只调用内部 Agent API：

- `POST /internal/v1/game-servers`：申请分配实例；
- `POST /internal/v1/game-servers/{id}/stop`：请求优雅停止；
- `GET /internal/v1/game-servers/{id}`：状态与资源；
- `POST /internal/v1/matches/{id}/result`：提交已验证的比赛结果；
- `POST /internal/v1/matches/{id}/replay-ready`：回放上传成功回调。

Agent API 仅允许私网访问并做服务间认证，不对公网开放。

## 10. PostgreSQL 数据模型

### 10.1 核心表

| 表 | 用途 | 关键字段 |
|---|---|---|
| `player_account` | 账号主体 | id、provider、provider_subject、status |
| `player_profile` | 玩家资料 | player_id、nickname、avatar_key |
| `game_map` | 地图目录 | map_id、revision、manifest、logical_map_hash、presentation_hash、map_root_hash |
| `game_room` | 房间元数据 | id、owner_id、status、map_id、max_players、team_slots |
| `game_match` | 比赛元数据 | id、room_id、status、seed、sim_version、content_catalog_hash、地图三类哈希、started_at、ended_at |
| `game_match_player` | 比赛参与者 | match_id、player_id、team_no、seat_no、civilization_id/version/hash、role、status |
| `game_match_result` | 结算数据 | match_id、player_id、team_result、stats_json |
| `replay_asset` | 回放资产索引 | match_id、object_key、format_version、sha256、size_bytes、status |

### 10.2 DDL 基线（可继续迁移细化）

```sql
CREATE TABLE player_account (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    login_provider VARCHAR(32) NOT NULL,
    provider_subject VARCHAR(160) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (login_provider, provider_subject)
);

CREATE TABLE player_profile (
    player_id UUID PRIMARY KEY REFERENCES player_account(id),
    nickname VARCHAR(32) NOT NULL,
    avatar_key TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_player_profile_nickname_lower
    ON player_profile (lower(nickname));

CREATE TABLE game_map (
    map_id VARCHAR(64) NOT NULL,
    revision INTEGER NOT NULL,
    title VARCHAR(120) NOT NULL,
    manifest JSONB NOT NULL,
    sha256 CHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (map_id, revision)
);

CREATE TABLE game_room (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    room_code VARCHAR(16) NOT NULL UNIQUE,
    owner_player_id UUID NOT NULL REFERENCES player_account(id),
    status VARCHAR(20) NOT NULL,
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    max_players SMALLINT NOT NULL DEFAULT 8 CHECK (max_players BETWEEN 2 AND 8),
    team_count SMALLINT NOT NULL DEFAULT 2 CHECK (team_count = 2),
    slots_per_team SMALLINT NOT NULL DEFAULT 4 CHECK (slots_per_team = 4),
    server_instance_id VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (map_id, map_revision) REFERENCES game_map(map_id, revision)
);
CREATE INDEX idx_game_room_status_created ON game_room(status, created_at DESC);

CREATE TABLE game_match (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id UUID NOT NULL REFERENCES game_room(id),
    status VARCHAR(20) NOT NULL,
    protocol_version INTEGER NOT NULL,
    simulation_version VARCHAR(40) NOT NULL,
    game_build VARCHAR(80) NOT NULL,
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    map_sha256 CHAR(64) NOT NULL,
    ruleset_sha256 CHAR(64) NOT NULL,
    rng_seed BIGINT NOT NULL,
    tick_rate SMALLINT NOT NULL DEFAULT 20,
    winner_team SMALLINT,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    replay_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (map_id, map_revision) REFERENCES game_map(map_id, revision)
);
CREATE INDEX idx_game_match_started ON game_match(started_at DESC);

CREATE TABLE game_match_player (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL CHECK (team_no IN (1, 2)),
    seat_no SMALLINT NOT NULL CHECK (seat_no BETWEEN 1 AND 4),
    role VARCHAR(20) NOT NULL DEFAULT 'PLAYER',
    final_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    joined_at TIMESTAMPTZ,
    disconnected_at TIMESTAMPTZ,
    PRIMARY KEY (match_id, player_id),
    UNIQUE (match_id, team_no, seat_no)
);

CREATE TABLE game_match_result (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    is_winner BOOLEAN NOT NULL,
    stats_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, player_id)
);

CREATE TABLE replay_asset (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID NOT NULL UNIQUE REFERENCES game_match(id) ON DELETE CASCADE,
    storage_provider VARCHAR(20) NOT NULL DEFAULT 'ALIYUN_OSS',
    object_key TEXT NOT NULL,
    format_version INTEGER NOT NULL,
    sha256 CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    duration_ms BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'UPLOADING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ready_at TIMESTAMPTZ
);
```

DDL 是起始基线，不是最终迁移文件。实施时需补充昵称保留策略、房间清理、审计字段、外键删除规则、数据保留策略和 Flyway/Liquibase 迁移。

### 10.3 v1.4 比赛内容锁定字段（正式迁移要求）

v1.3 的 `game_match.map_sha256` 不足以分别表达地图逻辑/表现/完整包哈希。v1.4 在进入联机比赛开发前通过 Flyway/Liquibase 增加以下字段和表；不要只修改实体类而不创建迁移。旧 `map_sha256` 作为兼容字段保留用于历史记录，新代码统一读取 `map_root_hash`，不得将其当作 `logical_map_hash`：

```sql
ALTER TABLE game_map
    ADD COLUMN logical_map_hash CHAR(64),
    ADD COLUMN presentation_hash CHAR(64),
    ADD COLUMN map_root_hash CHAR(64);

ALTER TABLE game_match
    ADD COLUMN ruleset_version VARCHAR(40),
    ADD COLUMN content_catalog_hash CHAR(64),
    ADD COLUMN map_logical_hash CHAR(64),
    ADD COLUMN map_presentation_hash CHAR(64),
    ADD COLUMN map_root_hash CHAR(64);

ALTER TABLE game_match_player
    ADD COLUMN civilization_id VARCHAR(96),
    ADD COLUMN civilization_pack_version VARCHAR(32),
    ADD COLUMN civilization_pack_hash CHAR(64);

CREATE TABLE match_content_pack (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    pack_id VARCHAR(96) NOT NULL,
    pack_type VARCHAR(32) NOT NULL,
    content_version VARCHAR(32) NOT NULL,
    root_hash CHAR(64) NOT NULL,
    PRIMARY KEY (match_id, pack_id)
);
```

迁移分两步执行：先新增可空字段并部署写入逻辑；完成新版本数据回填/切换后，再对新比赛路径实施 NOT NULL 约束或由事务层强制校验。正式比赛写入前，上述哈希/版本字段必须齐全；开发早期可先允许 NULL，但比赛启动门禁必须阻止不完整快照进入正式对局。历史 v1.3 测试记录若没有逻辑/表现哈希，不得伪造回填值，应标记为旧快照格式。

Replay Header 至少保存与 `game_match` 同样的 Game/Simulation/Protocol/Rules/Content Catalog/Map 三哈希/玩家文明 Pack 信息。数据库字段与 Replay Header 必须由同一 DTO/Schema 生成，避免双份合同漂移。


## 11. Redis Key 约定

统一前缀：`rts:`。所有有期限的数据必须设置 TTL，避免把 Redis 当持久化主库。

| Key | 内容 | TTL/策略 |
|---|---|---|
| `rts:player:{playerId}:session` | 玩家在线会话、设备连接信息 | 会话 TTL |
| `rts:room:{roomId}:state` | 房间状态、当前服务器实例 | 房间生命周期 |
| `rts:room:{roomId}:members` | 房间成员与席位 | 房间生命周期 |
| `rts:match:{matchId}:server` | 比赛服务器地址、端口、状态 | 比赛生命周期 |
| `rts:match:{matchId}:reconnect:{playerId}` | 重连窗口与席位令牌摘要 | 重连宽限期 |
| `rts:match:{matchId}:spectator` | 观战连接和延迟游标 | 观战生命周期 |
| `rts:agent:{serverId}:heartbeat` | Agent 心跳 | 短 TTL，过期即标记不健康 |

玩家资产、比赛最终结果、回放索引等长期数据必须写入 PostgreSQL；比赛内实时状态保存在 Godot 游戏服务器内存中，并通过快照/回放持久化。

## 12. 客户端与独立 App 导出路线（ADR-0013）

### 12.1 Godot 完整客户端

Godot 4.8 直接承载完整客户端 App：`Boot.tscn` 是唯一启动入口，负责 AI 难度设置（`WarfireUserSettings`）、进入 Battle 和大厅退出 App；`Battle.tscn` 承载单机/联机对局；`Replay.tscn` 承载回放播放。项目不保留 uni-app x 外壳、UTS Bridge、Android 宿主跳转或 iOS Engine-resident 宿主。

大厅启动后停留在大厅，不自动进入 Battle，不暂停 SceneTree，不静音音频。Battle 中顶部退出、准备层/暂停层/结算层退出以及 Back 触发的退出统一停止模拟、音频和网络，清理暂停状态后返回 Godot 大厅；比赛内退出不得结束 App。

### 12.2 Android

Android 使用 Godot 标准 `Android` 导出预设生成本地 Debug APK，不经过旧 uni-app/UTS 宿主或 ProcessPhoenix 返回链路。构建脚本为 `tools/build_android_debug_apk.sh`，输出到 `game/godot/build/android/lobby-<timestamp>/Warfire.apk`，并校验包名、versionCode、ARM64 Godot 运行库及旧宿主标记。Android 大厅“退出 App”使用 `get_tree().quit()` 真正结束进程。

### 12.3 iOS

iOS 使用 Godot 标准 `iOS` 导出预设生成 Xcode 工程，再由 `tools/build_ios_debug_ipa.sh` 使用当前 Development Profile 签名导出独立 Debug IPA，输出到 `game/godot/build/ios/lobby-<timestamp>/Warfire.ipa`。脚本校验 codesign、Bundle ID、版本与旧宿主残留。

iOS 大厅的“退出 App”只在 Debug QA 且用户明确点击时允许调用 `OS.kill`；iOS Release 隐藏该按钮，保留系统手势退出。比赛内返回大厅永远只关闭当前 Battle 场景，不调用 `OS.kill`。当前使用开发调试标识 `com.warfire.game`，正式 Bundle ID 和发布签名在发布阶段另行确定。

### 12.4 构建约束

Godot Editor、Godot 导出模板与 Android/iOS 导出产物必须同版本。所有正式构建必须通过脚本自动执行，禁止依赖 HBuilderX、DCloud 云/离线打包或手工替换宿主 Framework/PCK。`apps/native-smoke/` 已从仓库移除并转为本机历史归档；`godot_runtime_bridge.gd` 保留为兼容输入与测试 fixture，不是产品入口、构建或发布路径。

## 13. 阿里云 Linux 部署方案

### 13.1 初期部署拓扑

开发/测试阶段可先使用阿里云 ECS + Docker Compose 部署：

- Nginx：HTTPS 入口和静态资源代理；
- Spring Boot API：公网业务 API；
- Game Server Agent：内网管理 Godot Headless 进程；
- Godot Headless：按比赛启动独立进程/实例；
- PostgreSQL 16.15（16–18 受支持主版本内固定补丁版本和镜像 digest）；
- Redis；
- Replay Uploader：将回放文件上传 OSS。

稳定性和并发量验证后，优先将 PostgreSQL、Redis 迁移到阿里云托管服务，游戏服务器继续部署在 ECS。回放和地图大文件存 OSS，不长期堆放在 ECS 系统盘。

### 13.2 端口与网络安全组

- TCP 443：公开 API/大厅 HTTPS；
- UDP 游戏端口范围：只对客户端开放，按 Agent 动态分配；
- WebSocket 大厅复用 HTTPS 入口；
- PostgreSQL 默认 5432、Redis 默认 6379：仅私网访问，不开放公网；
- Agent 控制接口：仅私网访问；
- SSH：限制来源 IP，禁止密码登录，使用密钥并启用最小权限账号。

生产环境必须使用 TLS，业务访问令牌与游戏 Join Ticket 分离。Join Ticket 短时有效、绑定 Match/Player/Role/Nonce。游戏 UDP 包需考虑身份验证、重放保护、速率限制和完整性校验；正式上线前评估 AEAD/DTLS 或等效安全封装，不能把 CRC 当作安全机制。

### 13.3 进程与资源隔离

每个比赛建议由一个 Godot Headless 进程承载，便于崩溃隔离、日志归档和单房间重启。Agent 负责分配端口、生成只读配置、启动进程、采集退出码和 CPU/内存指标，并在比赛正常结束后清理。

不要让对公网 API 进程直接接受任意命令行参数来执行系统命令。Agent 必须校验房间配置，限制可执行文件路径、参数白名单、进程数量和资源配额。

### 13.4 备份

PostgreSQL 定期备份并测试恢复；Redis 按其缓存定位可重建；OSS 配置版本/生命周期策略；回放上传后校验 SHA-256。至少每季度做一次恢复演练。

## 14. 性能、可观测性与测试标准

### 14.1 初始性能验收目标（可在压测后调整）

| 维度 | 初始目标 |
|---|---|
| 玩家数 | P1/LEGACY：8 人同时在线（4V4）；TARGET：3V3/6 人（600 总人口设计基线，800 实体仅压力档） |
| 模拟 Tick | P1：20Hz（现有预算）；TARGET：30 Tick/s 初始测试基线，p95/p99 以迁移专项压测批准，不预写保证值 |
| 客户端渲染 | 测试设备上目标稳定 60 FPS；低端设备需要单独定义降级标准 |
| 单位规模 | 建立 100、200、300 个移动单位的阶梯压测场景 |
| 快照 | P1：现有 10Hz；TARGET：15 Hz 增量快照初始测试基线，最终频率与带宽 UNSET/压测 |
| 断线重连 | 在宽限期内恢复到服务器当前状态，不产生重复命令 |
| 观战 | 观战者不占 8 个玩家席位；默认公开延迟 60 秒 |
| 回放 | 完整播放、暂停、倍速、跳转；哈希校验通过 |

Tick 的 50ms 是 20Hz 的硬时间预算；若 p95 接近预算，应优化而不是简单提高 Tick Rate。性能测试设备型号、网络条件、地图规模和单位组成必须写入报告。

### 14.2 必须采集的指标

服务器：Tick duration、Tick overrun count、活跃单位数、建筑数、每 Tick 寻路次数、命令队列长度、快照字节数、UDP 收发速率、丢包、RTT、房间 CPU/内存、玩家断线/重连数。

回放：录制写入延迟、分块大小、OSS 上传耗时/失败率、回放文件大小、SHA-256 校验失败数、Seek 时间。

Backend：API 延迟、错误率、房间创建/加入成功率、Agent 分配耗时、PostgreSQL 连接池、Redis 命中率和队列积压。

### 14.3 自动化测试层级

1. GDScript 单元测试：经济、命令校验、伤害、寻路、迷雾权限、胜负。
2. 模拟测试：固定地图和种子，跑大量 Tick，检查不变量和崩溃。
3. 协议测试：版本不匹配、重复序号、乱序、丢包、超大包、非法实体 ID。
4. 回放测试：同一回放多次播放，校验关键帧和最终结果哈希。
5. 后端集成测试：建房、加入、开始、结算、回放索引和过期票据。
6. 原生集成测试：Android/iOS 启动 Godot、前后台切换、返回大厅、内存释放。
7. 联机回归：TARGET 3V3/6 客户端 + 600 人口/800 实体压力场景；旧 4V4/8 客户端作为 LEGACY 回归保留，不作为新版正式发布门禁。

## 15. 分阶段技术验证与验收关卡

| 阶段 | 目标 | 通过标准 |
|---|---|---|
| P0 独立客户端 App | Godot Boot 大厅 + Battle + Replay 在 Android/iOS 独立运行 | 双端构建/签名通过；大厅停留、难度持久化、进入游戏、比赛内返回大厅、再进新局和大厅退出 App 符合 ADR-0013 |
| P1 单机核心 | 一张地图完成采集、建造、训练、移动和基础战斗 | 可从开始玩到胜负结算；规则由 Simulation 层驱动 |
| P2 服务器权威 | Headless Server 接受命令并同步状态 | 客户端不能伪造资源、伤害、位置和胜负；重连全量快照成功 |
| P3 联机（过渡） | P1 当前 4V4/8 人 Legacy 房间与重连/LAN 回归；TARGET 3V3/6 人须先完成 P1 后 Java 迁移专项 | P1 保留现有运行系统；目标 30 Tick/15 Hz/协议/3V3 由独立验收批准，不用 4V4 作为新版门禁 |
| P4 观战/回放与离线资源包 | 同局观战、赛后回放、离线资源包校验/回滚（在线更新 DEFERRED） | 观战只读且有延迟；回放可播放、暂停、倍速、Seek 和校验；离线包失败不覆盖使用中版本 |
| P5 运营可运维 | 阿里云 Linux 部署 | 自动部署、日志、健康检查、备份恢复和服务器进程监管可用 |

**最高风险优先级：** 保持双端独立导出、字体/安全区与真机生命周期稳定。ADR-0013 已移除嵌入式宿主风险，但每次 Godot/导出模板升级仍需完成 Android 与 iOS 独立 App 构建、启动、返回大厅和退出验证。

## 16. Codex 执行约定

Codex 开始写代码前必须先阅读本蓝图，并按 P0 → P1 → P2 → P3 → P4 → P5 顺序执行。除非用户明确要求，不得一次性生成全部系统。

1. 每阶段先输出实现方案、文件变更清单、风险和验收测试，再开始修改。
2. 先实现端到端最小闭环，再扩展模块；禁止只生成大量空类和 TODO。
3. 游戏规则只能位于 Godot `simulation/` 与对应领域模块；表现层不得实现权威规则。
4. Backend 不重复计算寻路、单位移动、攻击伤害和资源变化。
5. 游戏网络协议必须有版本号、消息长度、序号、输入校验和明确错误码。
6. 数据库变更必须通过 Flyway 或 Liquibase 迁移文件提交，禁止只在本地手工改库。
7. 所有时间、随机种子、地图/规则版本、回放版本必须可追踪。
8. Android/iOS 使用 Godot 导出预设与脚本构建；平台差异（例如 iOS 大厅退出策略）封装在客户端小范围辅助函数中，不在玩法/模拟层写平台分支。
9. 每个阶段必须包含自动化测试、构建结果和真机验收记录；未通过 P0 不开始完整玩法开发。
10. 不添加 HarmonyOS、支付、广告、商城等当前明确排除的功能。

## 17. 仍需通过垂直切片冻结的参数

v1.4 已明确首发主模式、经济资源类型、四阶段结构、主基地胜负逻辑和移动端输入模型。以下属于需要实测/平衡后填写到 Definition/Profile 的参数，不属于由 Codex 自行决定的产品规则：

- StartingProfile：初始农民数量、食物/木材/黄金数量、初始人口上限、初始视野。
- Economy：采集速率、携带量、交付效率、资源源储量/再生规则、住房人口增量。
- Production/Combat：单位成本、建造/生产/研究 Tick、生命、伤害、护甲、射程、冷却、索敌范围和兵种克制倍率。
- Age/Technology：四阶段名称、本地化文本、前置条件、解锁清单、升级成本和研究时间。
- Match/Map：单局时限、标准地图尺寸、单位总量上限、观战人数上限与实际观战延迟；公开观战延迟沿用 60 秒初始建议，须压测/反信息泄露评审后冻结。
- Visual/Input：基础源图像素密度、最终调色板、触控布局、缩放边界、编队槽位数量和三档画质预算。
- Platform：最低支持 Android/iOS 版本和具体最低性能设备，必须通过发布目标与真机测试确认。

参数必须存储在版本化 Profile/Definition，不得散落在核心代码。冻结过程需记录测试地图、Seed、设备、样本、结果和批准版本；如需改变玩法规则本身，必须提交 ADR。

## 17.1 进入开发前必须完成的决策门禁

1. 项目负责人确认 `GAMEPLAY_SPEC.md` 的主基地胜负、单玩家基地被毁后的存续规则和比赛时限结算。
2. 项目负责人确认 `MOBILE_RTS_INPUT_SPEC.md` 的显式框选模式、单指/双指镜头语义和建造操作。
3. 首轮垂直切片验证 2:1 投影在 Android/iOS 目标尺寸下的可读性。
4. Godot 独立客户端 Boot 大厅、Battle 返回大厅与 Android/iOS 导出链路按第15章 P0 验收后，后续客户端发布仍需重新执行双端构建和真机门禁。
5. 数值不需要在规范阶段全部定死，但第一张可玩地图必须有可运行的 StartingProfile、EconomyProfile、Age/Technology Profile 和 Balance Profile。

## 18. 主要风险与应对

| 风险 | 级别 | 应对 |
|---|---|---|
| Godot 独立 App 在 Android/iOS 导出、生命周期或签名上出现平台回归 | 中 | 固定 Godot 与导出模板版本；每次升级使用独立 App 构建脚本和双端启动/返回/退出回归 |
| RTS 大量单位寻路造成 Tick 超时 | 高 | 逻辑与渲染分离；路径缓存；后续 Flow Field；持续压测 |
| 观战暴露实时战术信息 | 中 | 默认延迟观战；服务端角色隔离；权限按视角裁剪 |
| 回放跨版本不兼容 | 中 | 记录 sim_version、规则哈希、关键帧和回放格式版本 |
| 客户端伪造游戏状态 | 高 | 服务端权威；客户端只提交意图；命令严格校验 |
| Godot 与 Backend 规则分叉 | 高 | 模拟规则只在 Godot；后端仅管理业务和结果元数据 |
| 回放文件占用 ECS 磁盘 | 中 | OSS 存储；本地短期缓冲；生命周期策略 |
| 新版引擎升级引入原生集成回归 | 中 | 固定版本和模板；升级必须通过 Android/iOS 回归门禁 |

## 19. 官方技术依据与参考链接

以下链接用于验证本蓝图的版本和集成事实，查阅日期为 2026-12-12：

1. Godot 4.8 Stable 发布页（2026-12-10）：https://godotengine.org/download/archive/4.8-stable/
2. Godot 版本策略：https://docs.godotengine.org/en/stable/about/release_policy.html
3. Godot Android Library（ADR-0013 前宿主嵌入调研，历史参考）：https://docs.godotengine.org/en/stable/tutorials/platform/android/android_library.html
4. Godot 嵌入 Android 项目（ADR-0013 前宿主嵌入调研，历史参考）：https://docs.godotengine.org/en/stable/tutorials/platform/android/embedding_in_android_projects.html
5. Godot 4.8 iOS 导出：https://docs.godotengine.org/en/4.8/tutorials/export/exporting_for_ios.html
6. Godot 4.8 iOS 编译与 apple_embedded_xcode（ADR-0013 前嵌入调研，当前客户端使用独立 App 导出）：https://docs.godotengine.org/en/4.8/engine_details/development/compiling/compiling_for_ios.html
7. Godot 4.8 Android 导出：https://docs.godotengine.org/en/4.8/tutorials/export/exporting_for_android.html
8. PostgreSQL 版本策略与支持状态：https://www.postgresql.org/support/versioning/
9. PostgreSQL 19.0 发布说明：https://www.postgresql.org/docs/19/release-19.html
10. PostgreSQL 16.15 发布说明：https://www.postgresql.org/docs/16/release-16-15.html

---

**架构结论：** 以 Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）同时承载 2D RTS 客户端和 Headless 服务端，以 Spring Boot 管理业务，以 PostgreSQL/Redis 保存业务数据与缓存，以阿里云 ECS 承载业务和比赛进程、OSS 保存回放（ADR-0013）。


# 附录 A：文明插件化架构正式技术规范（v1.2）

> 本附录是《烽火纪元》强制性架构规范，优先级高于一般实现偏好。所有新增文明、兵种、建筑、科技、技能及文明特色必须遵守本规范。与本文冲突的实现必须先修改架构决策并经项目负责人批准，不得由开发者或 Codex 自行绕过。

## A.1 已确认决策

| 决策项 | 正式约束 |
|---|---|
| 文明交付方式 | 所有正式文明随 App 版本内置；新增文明需要发布 App 更新 |
| 内容可插拔性 | 文明以独立内容包组织，通过统一加载、校验、注册机制接入 |
| 新增普通文明 | 只新增数据、配置、本地化文本和美术/音频资源，不修改游戏核心业务代码 |
| 特色能力 | 预设效果系统 + 可扩展声明式技能规则系统 |
| 可执行代码 | 文明包不得携带或执行 GDScript、C# 程序集、原生动态库、脚本字节码或其他可执行逻辑 |
| 平台 | Android、iOS；鸿蒙不在当前范围 |
| 联机一致性 | 比赛开始时锁定游戏规则、文明包、地图包和资产清单版本/哈希 |
| 数据库 | 不因新增文明而增加专属表、专属列或执行数据库迁移 |

**解释：**“可插拔”指内容包可被独立添加、移除、启用、禁用、校验和注册；不是允许在运行时下载并执行新代码。当前选择“内置交付”，因此新增文明随新 App 版本发布，但文明系统本身仍必须保持模块化和数据驱动。

## A.2 架构目标与非目标

### 目标

1. 新增一个常规文明时，只需增加一个文明内容包。
2. 内容包由机器可校验的清单、Schema 版本、文明定义、实体定义、科技、技能规则、本地化和资源组成。
3. 所有游戏模块通过稳定的 ID 和 `ContentRegistry` 查询内容，不依赖具体文明目录或文明 ID。
4. 已有通用效果可组合出大多数文明差异；新的特殊玩法优先抽象成可复用的声明式能力。
5. 内容校验失败时必须在开发/构建阶段阻断；运行时不得静默加载不完整文明。
6. 客户端、权威服务器、观战和回放使用同一份已锁定的内容版本。
7. 增加文明不得改变既有文明行为、既有比赛数据或数据库结构。

### 非目标

- 不建设允许玩家上传并执行任意脚本的 Mod 平台。
- 不允许文明包自带任意 GDScript、C#、GDExtension 或原生插件。
- 不要求首版提供游戏内文明编辑器。
- 不允许为追求“配置化”而把整个游戏做成无限制、不可调试的通用解释器。
- 不承诺所有未来想象中的新玩法都能仅靠配置完成；真正的新机制允许扩展一次通用引擎能力，再由多个文明复用。

## A.3 核心分层

文明内容系统是横切基础设施，不属于某一个文明，也不应被 World、Entity、Economy 等单一模块私有化。

```text
Built-in Civilization Packs
  ├── civ.china
  ├── civ.rome
  ├── civ.egypt
  └── civ.mongol
          |
          v
ContentPackLoader -> ContentValidator -> ContentRegistry
          |                                  |
          v                                  v
 Asset Resolver                       Typed Definitions
                                             |
                    +------------------------+----------------------+
                    |                        |                      |
                World/Entity              Economy/Combat          AI/UI
                    |                        |                      |
                    +----------- EventBus / EffectSystem -----------+
                                             |
                                  Authoritative Simulation
```

### 分层职责

| 层 | 职责 | 禁止事项 |
|---|---|---|
| Content Pack | 声明文明、单位、建筑、科技、技能和资源引用 | 不写游戏流程代码 |
| Loader | 定位、读取、解析内容包 | 不执行包内代码 |
| Validator | Schema、引用、依赖、数值范围和资源完整性检查 | 不自动修复未知字段 |
| Registry | 按稳定 ID 注册、索引、查询定义 | 不按文明名称写分支 |
| Rule Engine | 解释受限声明式条件和效果 | 不执行任意表达式/脚本 |
| Game Modules | 消费通用 Definition、事件和效果 | 不硬编码文明 ID |
| Presentation | 根据定义选择纹理、动画、音效 | 不决定权威战斗结果 |

## A.4 内容包目录与清单

建议仓库结构：

```text
game/godot/
├── core/
│   ├── content/
│   │   ├── content_pack_loader.gd
│   │   ├── content_validator.gd
│   │   ├── content_registry.gd
│   │   ├── content_manifest.gd
│   │   ├── asset_resolver.gd
│   │   └── schema/
│   ├── rules/
│   │   ├── event_bus.gd
│   │   ├── condition_evaluator.gd
│   │   ├── effect_executor.gd
│   │   └── rule_engine.gd
│   └── definitions/
│       ├── civilization_definition.gd
│       ├── unit_definition.gd
│       ├── building_definition.gd
│       ├── technology_definition.gd
│       └── ability_definition.gd
└── content_packs/
    ├── core/
    └── civilizations/
        ├── china/
        ├── rome/
        └── egypt/
```

每个文明包必须自包含，目录示例：

```text
civ.mongol/
├── manifest.json
├── civilization.json
├── units/
├── buildings/
├── technologies/
├── abilities/
├── rules/
├── localization/
│   ├── zh-CN.json
│   └── en-US.json
└── assets/
    ├── sprites/
    ├── animations/
    ├── audio/
    └── icons/
```

内容包不得依赖另一个文明包中的私有资源。公共资源必须放在 `core` 或显式声明的公共内容包中。

### manifest.json 示例

```json
{
  "schema_version": 1,
  "pack_id": "civ.mongol",
  "pack_type": "civilization",
  "display_name_key": "civilization.mongol.name",
  "content_version": "1.0.0",
  "min_game_version": "1.0.0",
  "max_game_version": null,
  "dependencies": [
    { "pack_id": "core.base", "version_range": "^1.0.0" }
  ],
  "entry_definition": "civilization.json",
  "locales": ["zh-CN", "en-US"],
  "asset_manifest": "assets.manifest.json"
}
```

约束：
- `pack_id` 全局唯一、稳定、不可因翻译或 UI 展示名称变化而改变。
- 使用语义化版本；`schema_version` 与 `content_version` 分离。
- 依赖必须显式声明；首版文明包原则上只依赖 `core.base`。
- 清单中的路径必须相对包根目录，拒绝 `..` 路径穿越和绝对路径。
- 所有资源必须出现在资产清单中，并通过构建期存在性检查。
- 未知的必填字段、重复 ID、循环依赖、缺失引用均为构建失败。

## A.5 数据模型与 ID 规范

所有内容使用稳定、命名空间化 ID：

- 文明：`civ.mongol`
- 单位：`unit.mongol.horse_archer`
- 建筑：`building.mongol.khanate_camp`
- 科技：`tech.mongol.composite_bow`
- 技能：`ability.mongol.keshik_charge`
- 效果：`effect.mongol.cavalry_mobility`
- 标签：`tag.cavalry`、`tag.ranged`

ID 不得使用中文名称、数组序号或资源文件名作为主键。删除内容后不得把旧 ID 分配给另一种含义的内容。重命名展示文本不改变 ID。

### 文明定义示例

```json
{
  "id": "civ.mongol",
  "name_key": "civilization.mongol.name",
  "description_key": "civilization.mongol.description",
  "faction_tags": ["faction.nomadic"],
  "starting_profile": "profile.mongol.standard",
  "unit_roster": [
    "unit.mongol villager",
    "unit.mongol.horse_archer"
  ],
  "building_roster": [
    "building.mongol.khanate_camp"
  ],
  "technology_tree": "tech_tree.mongol",
  "passive_ability_ids": [
    "ability.mongol.mounted_mobility"
  ],
  "presentation": {
    "banner": "res://content_packs/civilizations/civ.mongol/assets/icons/banner.png",
    "portrait": "res://content_packs/civilizations/civ.mongol/assets/icons/portrait.png"
  }
}
```

> 注意：上面 `unit_roster` 的第一项仅用于说明引用形式，正式数据必须严格使用 `unit.mongol.villager` 这样的统一 ID；Schema 校验应拒绝包含空格的非法 ID。

### 定义对象最低字段

| Definition | 必须字段 |
|---|---|
| CivilizationDefinition | id、name_key、description_key、starting_profile、unit_roster、building_roster、technology_tree、passive_ability_ids |
| UnitDefinition | id、tags、cost、hp、attributes、weapon/attack_profile、movement_profile、visual_profile |
| BuildingDefinition | id、tags、cost、footprint、hp、construction_time、production/technology queues、visual_profile |
| TechnologyDefinition | id、cost、research_time、prerequisites、effects |
| AbilityDefinition | id、trigger、conditions、effects、cooldown/duration（按类型要求） |
| EffectDefinition | id、operation、target_selector、parameters、stacking_policy |

具体数值单位必须统一：距离使用世界单位或网格单位中的一种；时间统一使用秒或 Tick；倍率使用明确的乘数格式；资源成本使用整数最小单位。禁止同一字段在不同文明中混用单位。

## A.6 声明式技能规则系统

### 设计原则

技能系统采用“事件触发 + 条件判断 + 目标选择 + 预设效果”的声明式规则，不允许配置中嵌入代码、任意表达式或脚本字符串。

```text
Game Event
   -> Trigger Match
   -> Condition Evaluator
   -> Target Selector
   -> Effect Executor
   -> Authoritative State Change
```

### 首版允许的触发器

- `PASSIVE_ACTIVATED`
- `UNIT_CREATED`
- `UNIT_SELECTED`（仅表现/UI，不得改变权威状态）
- `UNIT_ORDER_ACCEPTED`
- `UNIT_ATTACK_STARTED`
- `UNIT_ATTACK_HIT`
- `UNIT_DAMAGED`
- `UNIT_KILLED`
- `UNIT_DIED`
- `BUILDING_COMPLETED`
- `RESOURCE_GATHERED`
- `TECH_RESEARCHED`
- `ABILITY_CAST`
- `ABILITY_EXPIRED`
- `MATCH_PHASE_CHANGED`

触发器必须由游戏核心统一发出，内容包不能自行伪造权威事件。

### 首版允许的条件操作符

`ALL`、`ANY`、`NOT`、`EQ`、`NE`、`GT`、`GTE`、`LT`、`LTE`、`IN`、`HAS_TAG`、`OWNER_IS_SELF`、`TARGET_IS_ENEMY`、`RESOURCE_AT_LEAST`、`HEALTH_PERCENT_BELOW`、`DISTANCE_WITHIN`。

条件树必须有最大深度、最大节点数和求值预算；拒绝循环引用和未知操作符。禁止 `eval`、任意 GDScript 表达式、动态方法名、文件/网络访问和反射调用。

### 首版允许的效果操作

`ATTRIBUTE_ADD`、`ATTRIBUTE_MULTIPLY`、`RESOURCE_ADD`、`RESOURCE_COST_MODIFY`、`PRODUCTION_TIME_MODIFY`、`DAMAGE_ADD`、`DAMAGE_MULTIPLY`、`DAMAGE_REDUCTION`、`HEAL`、`APPLY_STATUS`、`REMOVE_STATUS`、`SPAWN_ENTITY`、`UNLOCK_TECH`、`REVEAL_AREA`、`SET_COOLDOWN`。

效果操作必须在代码中通过固定注册表显式注册；每个操作定义参数 Schema、目标类型、权限、执行阶段、叠加规则和测试。未知操作必须拒绝加载，不能降级为忽略。

### 规则示例：骑兵移动速度被动加成

```json
{
  "id": "ability.mongol.mounted_mobility",
  "trigger": "PASSIVE_ACTIVATED",
  "conditions": [
    {
      "op": "HAS_TAG",
      "subject": "owner_unit",
      "tag": "tag.cavalry"
    }
  ],
  "target_selector": {
    "scope": "OWNER_UNITS",
    "required_tags": ["tag.cavalry"]
  },
  "effects": [
    {
      "operation": "ATTRIBUTE_MULTIPLY",
      "attribute": "move_speed",
      "value": 1.15,
      "duration": null,
      "stacking": "UNIQUE_SOURCE"
    }
  ]
}
```

该规则仅作为格式示意。实际被动效果的触发语义应由 `PASSIVE_ACTIVATED` 的引擎定义统一处理，不能在每个文明包中自行解释。

### 安全与确定性约束

- 规则执行必须是确定性的；禁止读取系统时间、随机数全局状态、设备信息或网络外部数据。
- 随机行为必须使用比赛 Seed 派生的受控随机流，并记录必要状态。
- 效果只能通过 Simulation Command/Effect API 修改权威状态，不允许直接修改任意 Node 属性。
- 规则有最大触发链深度、每 Tick 最大触发次数和效果数量上限，防止递归触发与性能攻击。
- 同一 Tick 的事件顺序、规则优先级和效果排序必须定义并测试。
- 同一来源效果的刷新、叠加、覆盖和互斥策略必须显式配置，不能依赖容器遍历顺序。

## A.7 效果系统与通用能力扩展流程

当新文明需求出现时，按以下顺序决策：

1. 检查现有 `EffectRegistry` 是否已有可表达的效果。
2. 检查现有 Trigger、Condition、Target Selector 是否能组合实现。
3. 若不足，判断是否为多个文明/玩法都可能复用的通用机制。
4. 若是通用机制，新增一个通用操作/触发器/条件，并提供 Schema、执行器、权限和自动化测试。
5. 若只是某个文明的一次性特例，优先重新设计玩法，使其落入现有通用机制；不得直接添加文明 ID 分支。
6. 经架构评审批准后才可增加新的通用引擎能力。

**L1 数据配置：** 新增单位、建筑、科技、普通属性和已有效果组合，不改核心代码。
**L2 声明式组合：** 通过已注册事件、条件、目标选择和效果组合新技能，不改核心代码。
**L3 通用机制扩展：** 新增一种可复用引擎能力，只实现一次，之后由任何文明配置复用。

L3 允许修改通用核心代码，但必须证明其不绑定某个文明，并附带至少两个不同内容包的使用示例或通用测试用例。

## A.8 内容加载、构建与平台交付

当前决定所有正式文明随 App 安装包内置，不提供服务器下载文明包或运行时安装新文明的功能。

- Godot 项目构建时扫描 `content_packs/civilizations/*/manifest.json`。
- 构建工具生成确定性 `content_catalog.json`，列出包 ID、版本、Schema、依赖、文件清单和 SHA-256。
- 资源可随 Godot PCK/应用资源包交付；不得依赖外部脚本执行。
- 启动时 Loader 读取 Catalog，按依赖拓扑排序加载；校验成功后一次性注册。
- 任一必需文明包失败时，开发构建必须失败；正式版本按产品策略禁用损坏包并记录严重错误，不允许把半初始化内容放入对局。
- Android/iOS 使用相同的逻辑内容目录与哈希算法；平台资源导入产物可不同，但逻辑定义必须一致。
- 新增文明需要 App 更新；内容包版本随 App 版本发布。
- 比赛创建时固定 `game_build_id`、`ruleset_version`、`content_catalog_hash`、每个文明的 `pack_id/content_version/pack_hash` 和 `map_id/map_version/map_hash`。
- 观战和回放只能使用比赛记录中对应的兼容内容版本；若本地 App 不包含所需版本，必须明确提示版本不兼容，不得用最新文明数据强行播放。
- 回放兼容策略：保留受支持的旧内容定义/必要快照，或要求用户安装兼容版本；禁止静默将旧回放映射到新数值。

## A.9 Content Registry API 契约

其他模块只依赖 Registry 接口，不依赖磁盘路径：

```gdscript
# 示意接口；实际实现需按 Godot 4.x 类型系统落地。
class_name ContentRegistry

func get_civilization(id: StringName) -> CivilizationDefinition
func get_unit(id: StringName) -> UnitDefinition
func get_building(id: StringName) -> BuildingDefinition
func get_technology(id: StringName) -> TechnologyDefinition
func get_ability(id: StringName) -> AbilityDefinition
func has_content(id: StringName) -> bool
func get_pack_version(pack_id: StringName) -> String
func get_content_catalog_hash() -> String
```

约束：
- 所有查询均使用稳定 ID。
- 查询不到定义时返回明确错误/Result，不得返回伪造默认对象。
- Registry 在比赛开始后只读；禁止对正在运行的比赛热替换定义。
- Registry 初始化完成后生成不可变 Match Content Snapshot。
- 服务器在创建比赛时对 Snapshot 做哈希并广播/记录。

## A.10 数据库与后端约束

文明包是游戏内容，不是用户生成的业务实体。首版数据库不得为每个文明创建独立表。

建议使用通用表/字段：
- `content_pack_release`：服务端发布清单元数据（可选；当前内置模式可由构建产物生成）。
- `match_record`：保存比赛规则、游戏构建、内容目录哈希和地图版本。
- `match_participant`：保存玩家、队伍、角色、文明 ID 和文明包版本。
- `replay_asset`：保存回放对象键、哈希、大小、编码版本和状态。

文明详细定义仍由 Godot 内容包提供；Spring Boot 只保存 ID、版本和比赛引用，不重复存储完整文明配置。

禁止：
- `china_civilization`、`rome_civilization` 等文明专属表。
- `china_attack_bonus` 等文明专属列。
- 每增加文明执行 Flyway/Liquibase 数据库迁移。
- 在 Java 中复制一套文明数值和技能计算逻辑。

## A.11 网络、观战和回放一致性

每个比赛必须有不可变的内容快照标识：

```json
{
  "game_build_id": "warfire-1.0.0+build.42",
  "protocol_version": 1,
  "ruleset_version": "1.0.0",
  "content_catalog_hash": "sha256:...",
  "map": {
    "id": "map.green_valley",
    "version": "1.0.0",
    "hash": "sha256:..."
  },
  "civilizations": [
    {
      "player_id": "p-1001",
      "civilization_id": "civ.mongol",
      "content_version": "1.0.0",
      "content_hash": "sha256:..."
    }
  ]
}
```

- 服务器必须验证客户端声明的兼容版本；客户端不能自行决定比赛内容。
- 观战者必须加载与比赛一致的内容快照。
- 回放文件记录命令流/关键状态快照、随机种子、Tick、内容快照、协议版本和校验点。
- 观战延迟不改变内容版本；只改变可见比赛时间点。
- 比赛中禁止热更新文明包、技能规则、地图定义或效果注册表。

## A.12 Codex 强制开发约束

以下规则必须写入仓库根目录 `AGENTS.md`，并在每个 Codex 任务开始时遵守：

1. 开发前先阅读本技术蓝图的文明插件化附录和 `AGENTS.md`。
2. 新增文明必须优先通过内容包完成；禁止先写文明专属逻辑再补配置。
3. 游戏核心模块不得出现具体文明 ID 的 `if/match/switch` 分支。
4. 不得通过文明名称、目录名或资源路径判断游戏规则。
5. 新增配置字段必须更新 Schema、示例包、校验器、文档和测试。
6. 新增效果/触发器/条件必须使用白名单注册，提供参数校验、确定性说明、性能预算和测试。
7. 禁止配置执行任意脚本、表达式、反射方法名、动态库或外部代码。
8. 禁止为单个文明修改数据库结构或增加专属后端逻辑。
9. 所有文明必须经过内容校验、启动加载测试、单机模拟测试、网络比赛测试、观战测试和回放测试。
10. 修改通用核心机制时，必须提供回归测试，证明所有既有文明不退化。
11. 每个新增文明提交必须包含内容清单、资源授权/来源记录、平衡性参数说明和兼容性测试结果。
12. 若需求无法由现有规则表达，先提交“通用能力扩展提案”，说明为什么不能配置实现、未来可复用场景、接口设计和安全边界，获得批准后再修改核心。

## A.13 自动化验收门禁

### 门禁 1：零核心代码新增文明测试

建立一个仅用于测试的 `civ.test_dummy` 内容包。新增该包时，只允许新增内容文件和资源，不允许修改：
- World、Entity、Economy、Command、Combat、AI、Network、Presentation 的业务代码；
- Content Loader、Validator、Registry、Effect Engine 的实现代码；
- 数据库 Schema 和后端文明专属代码。

测试必须证明：
1. Catalog 自动发现测试文明。
2. Schema 和引用校验通过。
3. Registry 可查询文明、单位、建筑、科技和技能。
4. 大厅/选文明 UI 可通过 ID 展示该文明。
5. 单机模拟可以生成并使用其实体。
6. 权威服务器能以该文明开局并完成比赛。
7. 观战者可加载该比赛内容快照。
8. 回放可使用对应内容版本播放。
9. 移除测试内容包后，既有文明仍正常工作。

任一项需要修改核心业务代码，验收失败。

### 门禁 2：配置负向测试

必须覆盖：
- 重复 ID；
- 未知 Schema 版本；
- 缺失资源；
- 无效资源路径/路径穿越；
- 缺失依赖、循环依赖；
- 不存在的单位/科技/效果引用；
- 未知 Trigger/Condition/Effect；
- 超出数值范围；
- 规则递归/触发次数超限；
- 非确定性字段或非法脚本字段；
- 内容哈希不一致。

### 门禁 3：兼容性与回归测试

- 新增文明不得改变既有文明的标准测试比赛结果。
- 同一版本相同 Seed 和命令序列应得到相同的权威模拟结果（在定义的确定性边界内）。
- 内容包顺序不得影响 Registry 结果和内容哈希。
- Android/iOS 逻辑内容目录生成的 Catalog Hash 必须一致。
- 回放必须校验内容哈希；不匹配时明确拒绝或进入兼容处理流程。
- 观战、断线重连和回放均有集成测试；旧 4V4/8 人仅作 LEGACY 回归，不作为新版正式发布门禁（ADR-0016）。

## A.14 新增文明的标准工作流

1. 复制官方文明模板，分配全新 `pack_id`。
2. 填写 `manifest.json` 与 `civilization.json`。
3. 配置单位、建筑、科技、起始经济和兵种编制。
4. 优先组合现有 Trigger、Condition、Target Selector、Effect。
5. 添加本地化和美术/音频资源。
6. 运行 `content_lint`、Schema 校验、引用检查、资产检查和哈希生成。
7. 运行单机模拟、功能/确定性/经济账本/性能测试、观战和回放回归；旧 4V4 仅作 LEGACY 回归。
8. 进行数值平衡与性能评估。
9. 通过审核后合入内容包目录，随 App 新版本发布。
10. 发布说明记录文明包版本、内容哈希、平衡性变化和兼容影响。

## A.15 Codex 提交检查清单

每次涉及文明系统的 PR/任务必须回答：

- [ ] 是否存在具体文明 ID 的核心代码分支？
- [ ] 是否把文明专属规则错误写入 World/Combat/Economy 等核心模块？
- [ ] 是否更新 Schema 和内容示例？
- [ ] 是否更新 Content Registry/Effect Registry 的契约文档？
- [ ] 是否通过确定性、权限和性能预算检查？
- [ ] 是否验证 Android/iOS 内容目录一致？
- [ ] 是否验证旧 4V4 LEGACY 回归（非新版门禁）、观战和回放兼容？
- [ ] 是否保证数据库无文明专属迁移？
- [ ] 是否保留旧内容版本所需的回放兼容信息？
- [ ] 是否附上资源来源和授权记录？

**违反任一强制项，不得合并。**

## A.16 版本与决策记录

- 本附录版本：`1.0`
- 对应总技术蓝图：`v1.2`
- 文明内容交付：内置，新增文明随 App 更新。
- 技能扩展：预设效果 + 可扩展声明式技能规则。
- 运行时下载可执行代码：禁止。
- 运行时下载文明内容包：当前版本不启用；未来若要开放，必须重新评估 iOS 平台规则、签名校验和版本兼容策略。
- 本附录为项目强制规范，除非项目负责人明确批准架构变更，不得降低约束。

---

# 20. 视觉规范与表现系统（v1.3 继承）

本章是项目级视觉方向的强制基线。详细规范见 `docs/art/ART_DIRECTION.md`、`docs/art/MAP_ART_GUIDELINES.md`、`docs/art/ASSET_SPECIFICATION.md`、`docs/art/ANIMATION_GUIDELINES.md` 和 `docs/art/VFX_GUIDELINES.md`。

## 20.1 视觉方向（已确认）

- **投影：** 2D 斜 45°、2:1 菱形网格伪等距；不得切换成纯俯视、横版或透视 3D 画面。
- **美术：** 轻写实手绘卡通；不采用纯像素风、照片级写实或高饱和玩具风作为主风格。
- **整体气质：** 历史战争题材、自然、沉稳、清晰、有适度细节；允许不同文明形成地域特色，但必须遵守统一轮廓、光照、材质和色彩规则。
- **主光源：** 默认左上方；所有地形、建筑、单位、植被与特效必须保持一致，特殊魔法光源仅作为局部效果。
- **色彩：** 地图以自然、适度低饱和色为主；己方/敌方/中立识别色不得被地表装饰覆盖。颜色 token 见 `ART_DIRECTION.md`，最终色值在视觉垂直切片通过后锁定。
- **视觉优先级：** 战斗单位与关键目标 > 建筑与资源 > 道路和大型地貌 > 植被装饰 > 地表微细节。
- **缩放：** 高倍缩放显示局部纹理与装饰；中倍保留主要材质和轮廓；低倍弱化微细节、保持阵营、单位、建筑和资源的识别。

## 20.2 视觉层与游戏规则隔离

美术纹理、动画、粒子、音效和镜头反馈只属于 Presentation。其任何变更不得改变服务端权威模拟、碰撞、寻路、伤害、资源、胜负、战争迷雾或回放结果。视觉效果不得作为权威状态来源。

## 20.3 动效原则

- 环境循环：水波、树冠/草丛风动、旗帜、火焰与烟雾；优先共享 Shader/批处理动画。
- 游戏交互：攻击、受击、死亡、采集、建造、升级和技能；由权威事件驱动表现。
- 粒子：采用分级质量和可见性管理；禁止每个静态装饰永久运行高成本粒子。
- 所有动效必须提供低画质降级；关闭粒子或降低效果时，不影响逻辑和竞技可读性。

## 20.4 资产验收

新资产必须通过轮廓识别、阵营识别、目标尺寸显示、最小设备缩放、光照一致性、动画循环、透明边缘、资源引用、版权来源和性能检查。未通过不得进入正式内容包。

---

# 21. 地图数据规范（v1.3 继承并由 v1.4 补充）

地图必须同时包含 **表现层（Rendering/Art）** 与 **逻辑层（Gameplay/Simulation）**，但二者使用稳定 ID 关联，不能互相推导或互相覆盖。必须分别计算 `logical_map_hash`（影响比赛规则）和 `presentation_hash`（只影响画面），并由 `map_root_hash` 覆盖完整地图内容；比赛锁定完整根哈希，Simulation 只依据逻辑哈希和逻辑数据。详见 `docs/maps/MAP_DATA_SPEC.md`。

## 21.1 投影与坐标

- 逻辑坐标使用整数网格 `(cell_x, cell_y)`；不得将屏幕像素坐标作为寻路、占地、资源点或出生点的主键。
- 视觉网格采用 2:1 菱形单元。基准世界尺寸建议 `128 × 64` world units；该数值是首轮制作基线，必须通过垂直切片在目标设备验证后冻结，源图分辨率可采用约 2× 绘制密度，不得把源像素尺寸当作逻辑坐标。
- 逻辑到屏幕映射：`screen_x = origin_x + (cell_x - cell_y) * cell_width / 2`；`screen_y = origin_y + (cell_x + cell_y) * cell_height / 2`。逆变换由统一 `MapProjection` 实现，禁止在各脚本重复编写公式。
- 单位、建筑、资源和装饰均保存逻辑锚点；渲染层根据投影、锚点、高度和遮挡规则计算位置。

## 21.2 地图数据层

地图至少包含：地图元信息、地形格、地表覆盖/过渡、阻挡、导航成本、建筑占地限制、资源出生点、玩家/队伍出生区、装饰实例、环境配置、随机种子和版本哈希。表现贴图不能代替阻挡和导航数据。

## 21.3 图层与遮挡

地面 TileMap 优先使用 `TileSet` 与多个 `TileMapLayer`；静态小型地表优先图集绘制，大型树木、建筑、资源和有动画对象使用可复用场景/实体表现。需遮挡的高大对象应采用明确的排序锚点和前后景拆分，不得依赖美术资源导入顺序碰运气。

## 21.4 自然分布

森林、灌木、碎石、花草和枯木使用固定 Seed 的规则化生成：区域掩码 + 聚类/间距约束 + 资产变体 + 人工覆盖。不得使用全图均匀随机撒点。生成结果必须可复现，且不得覆盖出生区、主要通道、建筑占地和资源交互区域。

## 21.5 地图公平性与校验

地图校验必须检查出生点数量和队伍分配、资源量/距离差异、主路径可达性、关键通道宽度、阻挡合法性、建筑可放置区、资源采集可达性、镜像/对称规则（若地图声明对称）、迷雾初始可见性和性能预算。规则阈值由地图模式配置，不能在编辑器中随意绕过。

---

# 22. Warfire Studio 架构（v1.3 继承）

Warfire Studio 是 Godot 编辑器内的开发者工具插件，负责内容创建、预览、校验、测试和导出。它不是游戏运行时模块，不参与比赛，不进入玩家端正式功能清单。详见 `docs/studio/`。

## 22.1 技术路线

- 基于 Godot 4.8 项目的 `EditorPlugin`、`@tool` GDScript 和标准 `Control` 场景实现。
- 自定义 Dock/面板仅作为 UI 集成层；若所用 Godot API 标记为 Experimental，必须隔离到 Adapter，不得让核心内容模型依赖它。
- 编辑器写入必须经过统一 Domain Service、Schema 和 `EditorUndoRedoManager`；不得通过随意修改场景树或静态变量绕过 Undo/Redo。
- 预览调用与正式游戏相同的 Definition、Renderer Profile 和 Validator；正式模拟规则仍由 `simulation/` 和领域模块执行。
- 编辑器可以驱动 Headless 测试进程，但不能复制一套独立的战斗/经济规则。

## 22.2 功能域

1. Map Studio：地图绘制、图层、装饰、资源/出生点、阻挡、导航、环境、平衡检查。
2. Asset Studio：纹理图集、动画、锚点、碰撞/占地元数据、音频、来源与授权。
3. Civilization Studio：文明阵容、起始配置、科技树、标签、被动技能和本地化。
4. Entity Studio：兵种、建筑、资源实体的属性、成本、攻击、移动、占地、生产与视觉配置。
5. Rule Studio：基于白名单 Trigger/Condition/Target/Effect 的声明式节点编辑器。
6. FX Studio：基于可信核心渲染器的动画、粒子、Shader Profile、音频与相机反馈配置。
7. Validation & Pack Builder：影响分析、差异、自动测试、哈希、签名、内容包与构建集成。

## 22.3 统一编辑模型

所有编辑器操作稳定 ID，不以中文名称、数组下标或文件名作为主键。编辑器读取/写入版本化内容定义；内容注册表在比赛开始后只读。工具不允许在比赛中热替换地图、文明、技能规则或效果注册表。

## 22.4 运行边界

内容包可以引用核心注册的视觉 Profile、动画模板、粒子模板和音效事件，但不得携带脚本、程序集、动态库、GDExtension、可执行场景或任意 Shader 代码。新增真正的通用行为必须走 L3 核心能力扩展评审。

---

# 23. 内容包与增量发布规范（v1.3 继承）

统一内容包定义见 `docs/content/CONTENT_PACK_SPEC.md`；版本策略见 `docs/content/CONTENT_VERSIONING.md`；打包流程见 `docs/pack/PACK_BUILDER_SPEC.md`。

## 23.1 交付格式

- 编辑器生成逻辑内容包（建议 `.wcp`，本质为受控 ZIP 容器），包含清单、版本化定义、白名单资源文件、哈希列表和测试报告引用。
- `Warfire Content Pack` 是源内容交换/审核格式；Godot PCK 是受控构建流程的引擎资源容器。两者不能混为一谈。
- PCK 只由可信构建流水线从通过校验的项目输入生成；不得加载用户上传或来源不可信的任意 PCK。
- TARGET 允许离线资源分包、Manifest、SHA-256/结构/依赖/兼容校验、受控离线切换/回滚与版本锁定；在线下载内容包/文明包/地图包、远程替换规则、局中热更新、任意 PCK 加载、不可信脚本与公网更新服务器/CDN 继续禁止并标为 DEFERRED，未来另立 ADR 与项目负责人确认（ADR-0022/ADR-0004）。

## 23.2 增量识别

Pack Builder 以文件路径、稳定内容 ID 和 SHA-256 比较基线版本，生成新增/修改/删除清单。增量包必须声明 `base_content_version`、`base_content_hash`、目标版本、Schema 版本和完整目标哈希。版本基线不匹配必须拒绝应用，不得猜测合并。

## 23.3 哈希与签名

内容文件采用稳定路径排序、固定编码和规范化清单序列化后计算 SHA-256。发布工件必须由受信任发布流水线签名；私钥不得进入 Git 仓库、客户端或内容包源目录。哈希用于完整性检测，签名用于来源认证，两者不可互相替代。

## 23.4 比赛与回放锁定

比赛创建时锁定 `game_build_id`、`simulation_version`、`protocol_version`、`ruleset_version`、`content_catalog_hash`、`map_id/map_version/map_root_hash/logical_map_hash/presentation_hash` 和文明包版本/哈希。客户端、服务器、观战和回放必须使用比赛对应内容版本；Simulation 以逻辑哈希确定规则输入，回放同时锁定表现哈希以保持历史画面一致；不兼容时明确拒绝或走经批准的兼容流程，禁止静默套用最新数据。

---

# 24. 自动化质量门禁（v1.3 继承并由 v1.4 补充）

所有内容变更必须经过分层验证。允许根据依赖关系缩小开发期测试集，但任何发布必须满足发布门禁。详见 `docs/testing/QUALITY_GATES.md`、`REGRESSION_TESTS.md` 和 `PERFORMANCE_BUDGET.md`。

## 24.1 基础门禁

- Schema/字段/范围/枚举校验。
- 稳定 ID 唯一性、引用、依赖图与循环依赖校验。
- 资源路径、文件类型、资源缺失、尺寸/导入、哈希与授权来源检查。
- 地图数据、出生点、资源可达、阻挡、通道、寻路、放置区与公平性检查。
- 技能规则白名单、参数、确定性、触发链深度和预算检查。
- 客户端/Headless 共享内容目录一致性与内容哈希检查。

## 24.2 影响分析测试

编辑器根据变更文件到内容 ID、引用依赖和系统模块的关系生成影响图。纯装饰贴图变化可执行资源/渲染检查；地图变化执行地图逻辑测试；单位/技能变化执行对应模拟和回归测试；核心 Simulation、Schema、Protocol、Effect Registry 变化必须执行完整核心回归。

影响分析只能决定附加测试集，不能跳过基础门禁、内容完整性测试和发布门禁。影响范围不确定时按更高级别执行。

## 24.3 发布门禁

发布前必须完成：Android 与 iOS 逻辑内容哈希一致、Schema 全量校验、资源完整性、固定 Seed 模拟、功能/确定性/经济账本/性能稳定/安全与漏洞回归、TARGET 3V3（600 人口、800 实体压力档）、观战/回放兼容、旧 4V4 Legacy 回归（不作为新版门禁）、版本/哈希锁定、发布签名及工件可复现检查。**不设文明/3V3 阵容胜率或强度排行门禁**（ADR-0023）。任一阻断级失败，禁止生成正式发行候选包。

## 24.4 基线与阈值

性能阈值必须绑定设备档位、地图规模、单位数量和运行场景；不得只凭开发机结果验收。初始模拟频率与 p95/p99 预算仍遵守第14章，内容工具应输出实际指标，超预算时失败或要求人工批准，不得静默放宽。

---

# 25. v1.4 配套规范文件索引

根目录 `AGENTS.md` 是 Codex 项目宪法。每个任务按 `docs/INDEX.md` 读取对应规范。新增地图必须同时遵守 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md`、`MAP_DATA_SPEC.md` 和 `CONTENT_PACK_SPEC.md`；地图任务模板与 PR 必须声明对应审查记录。

v1.4 新增：
- `docs/gameplay/GAMEPLAY_SPEC.md`：核心经济、时代、建筑、单位、战斗、队伍和胜负规则。
- `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`：移动端触控与交互状态机。
- `game/godot/schemas/v1/*.schema.json`：可执行 JSON Schema（Draft 2020-12）。

强化：`docs/maps/MAP_DATA_SPEC.md`、`docs/testing/REGRESSION_TESTS.md`、`docs/content/CONTENT_SCHEMA.md`、数据库比赛内容锁定字段和根目录 `AGENTS.md`。

---

# 26. v1.3 继承的 Godot 技术参考

以下为本版本采用的 Godot 4.8 官方文档入口；实际实现须以仓库固定的 Godot 版本文档为准，升级引擎时重新验证 API 和导出行为。

1. Godot 4.8 编辑器插件：https://docs.godotengine.org/en/4.8/tutorials/plugins/editor/making_plugins.html
2. Godot 4.8 编辑器运行代码（`@tool`）：https://docs.godotengine.org/en/4.8/tutorials/plugins/running_code_in_the_editor.html
3. Godot 4.8 TileMapLayer：https://docs.godotengine.org/en/4.8/classes/class_tilemaplayer.html
4. Godot 4.8 TileMap 使用指南：https://docs.godotengine.org/en/4.8/tutorials/2d/using_tilemaps.html
5. Godot 4.8 PCKPacker：https://docs.godotengine.org/en/4.8/classes/class_pckpacker.html
6. Godot 4.8 ProjectSettings（资源包加载）：https://docs.godotengine.org/en/4.8/classes/class_projectsettings.html

**v1.3 基础架构结论（客户端外壳部分由 ADR-0013 修订）：** 以 Godot 完整客户端 + Spring Boot + PostgreSQL/Redis + 阿里云部署架构为底座；以轻写实手绘伪等距视觉系统统一所有资产；以独立地图逻辑模型保证表现与模拟解耦；以 Warfire Studio 统一内容创作；以 Warfire Content Pack、版本/哈希/签名和 CI 门禁保证内容可追踪、可复现、可安全交付。新增地图必须同时遵循美术方向、地图美术、地图数据和内容包规范；新增文明继续遵循附录 A 的强制插件化架构。

# 27. v1.4 核心玩法与移动端操作基线

P1 过渡保留旧 1V1–4V4（4V4 LEGACY）；TARGET 唯一主模式为标准发展战，正式标准 3V3（6 人、每队 3 人），1V1/2V2 保留设计空间；每名玩家独立拥有主基地、经济、建筑、科技和单位（ADR-0016）。主循环为经济经营、基地建设、科技发展、军队生产、战术指挥和团队协同。具体规则与非目标见 `docs/gameplay/GAMEPLAY_SPEC.md`。

旧 `core.base 0.2.1` 的食物/木材/黄金为 P1/LEGACY；TARGET 仅食物与黄金两资源，木材/石材仅美术材质，农田永久停用（ADR-0017）。四阶段 `age.1`–`age.4` 保留；数值、起始资源、采集效率、单位成本、生产时间、攻击/护甲、人口和比赛时限均由 Definition/Profile 配置。第一张垂直切片先实现可完整对局的最小子集，不要求一次完成全部文明和科技树。

主胜利条件为摧毁敌方所有主基地；单个玩家主基地摧毁不直接判定整队失败，队伍仍可使用其余存活实体继续比赛。比赛时限到达后，按存活主基地数量、主基地剩余生命总比例、军事单位价值顺序判定；仍相同则平局。具体规范见 `GAMEPLAY_SPEC.md` 第 8 章。

移动端采用横屏与统一 `InputModeController`。单击选中/下达上下文命令；显式框选模式避免拖动冲突；单指空白拖动平移镜头，双指捏合缩放；建造、攻击移动、巡逻、维修和集结点使用明确命令模式。具体规范见 `MOBILE_RTS_INPUT_SPEC.md`。

**参考边界：** 研究《指尖帝国》的通用 RTS 核心循环、触屏优化、农民经济、时代发展、文明特色、兵种克制和团队协同；不得复制原作资产、专有表达、地图、UI 或具体数值。参考链接见 `GAMEPLAY_SPEC.md`。

# 28. v1.4 机器可执行内容 Schema

正式 Schema 位于 `game/godot/schemas/v1/`，基于 JSON Schema Draft 2020-12。包括 common、map、unit、building、civilization、ability、effect、technology、content-pack、content-catalog、resource、age、starting-profile、movement-profile、attack-profile 和 formation-profile。

统一 ID 正则：`^[a-z][a-z0-9_]*(\.[a-z0-9_][a-z0-9_]*)+$`。类型前缀后允许一个或多个语义段，因此 `map.green_valley`、`civ.china` 和 `unit.china.archer` 均合法。不得保留“必须恰好三段”的旧说明。

`AbilityDefinition.target_selector.scope` 首版允许 `SELF`、`OWNER_UNITS`、`OWNER_BUILDINGS`、`TARGET_UNIT`、`TARGET_UNITS`、`TARGET_BUILDINGS`、`AREA_AROUND_TARGET`；条件 `subject`（例如 `owner_unit`）与 Target Selector scope 是不同字段，不得混用。现有技能模板已统一为 `OWNER_UNITS`。

新增/修改字段必须同步更新 Schema、模板、Validator、Warfire Studio Inspector、文档和正/负向测试。Schema 错误阻断保存提交/正式加载/发布；不允许未知字段静默忽略。

# 29. v1.4 确定性模拟、回放与群体移动

P1 Simulation 临时使用 20 Tick/s；TARGET Java 权威模拟以 30 Tick/s 为初始性能测试基线（ADR-0015），逻辑更新不得依赖渲染帧率、设备系统时钟或网络包到达时间。权威生命、伤害、资源、Tick、路径成本采用整数；位置/速度如需要亚格精度，必须使用统一比例的定点整数表示。随机数使用比赛 Seed 派生的受控随机流。事件、命令、实体遍历和占位预约必须使用稳定排序。

原始比赛与回放使用相同 `simulation_version`、内容哈希、Seed 和接受命令序列，在配置的关键 Tick 检查点比较规范化 WorldState Hash。Hash 不包含表现节点、插值、粒子、音频和 UI。出现分歧必须输出首次分歧 Tick、实体 ID 和字段路径。详见 `REGRESSION_TESTS.md`。

首发群体移动采用整数网格 A* + 服务端占位预约 + 确定性局部避让；为同一目的地的单位按 Formation Profile 分配稳定槽位。动态障碍变化必须更新 Navigation Revision；卡住重寻路阈值由 Movement Profile 配置。Flow Field 只在性能数据证明需要时引入。详见 `MAP_DATA_SPEC.md`。

# 30. v1.4 比赛内容快照与数据一致性

比赛锁定至少包含 `game_build_id`、`simulation_version`、`protocol_version`、`ruleset_version`、`content_catalog_hash`、`map_id/map_revision`、`logical_map_hash`、`presentation_hash`、`map_root_hash`、随机 Seed、Tick Rate，以及每名玩家的文明 ID/版本/Pack Hash。

数据库 `game_match` 保存比赛主快照字段，`match_content_pack` 保存该比赛实际使用的所有内容 Pack ID/类型/版本/root_hash；`game_match_player` 保存玩家文明 ID/版本/Hash。Replay Header 必须携带相同快照引用和 Hash。完整 DDL 见 §10.3。

# 31. v1.4 范围和后置事项

v1.4 的开发范围不要求实现完整传输加密体系、STUN/TURN、客户端反作弊 SDK、复杂行为分析、DDoS 防护、灰度运营后台、排位/赛季、商业化或玩家 Mod。当前仍必须保留 Server Authoritative、输入校验、短时连接票据、私网数据库/Agent 和不可信客户端输入原则。完整公网发布安全审查在正式发行前单独执行，不作为当前游戏玩法垂直切片的前置任务。

# 32. v1.4 官方/参考资料

- 《指尖帝国》TapTap 官方游戏介绍：https://www.taptap.cn/app/17790/all-info（玩法研究参考；不得复制具体表达或内容资产）。
- 《指尖帝国》Apple App Store：https://apps.apple.com/cn/app/id959272198（玩法研究参考）。
- JSON Schema Draft 2020-12：https://json-schema.org/draft/2020-12
- Godot 4.8 文档：https://docs.godotengine.org/en/4.8/

**M0 治理后的结论：** 本蓝图保留为 P1 过渡/Legacy 工程合同；TARGET 架构由 [A v1.5](docs/烽火纪元美术与架构/01_游戏总体架构与核心系统设计方案_v1.5.md) 与 ADR-0015–0024 定义——Godot 4.8 客户端、Java 21/Spring Boot 业务/Netty 实时/纯 Java Simulation Core、30 Tick/15 Hz 初始测试基线、WSS/TLS/Protobuf、3V3（600 总人口设计基线、800 实体压力档）、食物/黄金双资源、古埃及 P1、2.5D Blender 与平面新地图。旧 4V4、三资源、旧地图/旧市场/旧农田与旧矢量仅保留 LEGACY；当前 P1 仍运行 Godot Headless/ENet/20 Tick，P1 后单独迁移，不混写成已实现。
