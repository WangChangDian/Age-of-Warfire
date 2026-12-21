# ADR-0015：服务器最终目标架构与 P1 研发过渡架构

- 状态：**已批准（TARGET / TRANSITIONAL）**
- 日期：2026-12-21
- 批准人：项目负责人
- 关联文档：[01 总体架构](../烽火纪元美术与架构/01_游戏总体架构与核心系统设计方案_v1.5.md)、[决策登记](../烽火纪元美术与架构/audit/DECISION_REGISTER.md)
- 关联 ADR：[ADR-0014](0014-disconnect-timeout-policy.md)、[ADR-0022](0022-offline-content-packs-and-version-locking.md)

## 1. 背景与当前实现（CURRENT / TRANSITIONAL）

当前仓库的实际联网实现仍是 P1 研发过渡架构：Godot Headless 权威模拟 + Spring Boot 控制面 + ENet/UDP + 20 Tick/s + 旧 4V4 Legacy 能力，同时保留本地 LAN、重连和旧协议测试。该实现服务当前可运行系统，不在 M0 中迁移或删除。

目标架构与当前实现必须分层表述：目标技术栈已确认，但 Java 权威内核、Netty/WSS、Protocol Buffers、30 Tick/s 和 15 Hz 增量快照尚未实现；具体吞吐、承载、快照频率调优、GC 与部署参数仍待压测，不写成已实现。

## 2. 已确认决策（TARGET）

1. 最终业务与实时服务采用 **Java 21 LTS + Spring Boot 业务服务 + Netty 实时网络 + 纯 Java Simulation Core**。Simulation Core 采用 ECS 思想 + DOD、Actor/Single Writer 房间并发模型；房间按不可变命令和 Entity ID 顺序修改状态。
2. 权威模拟初始性能测试基线为 **30 Tick/s**，网络增量快照初始测试基线为 **15 Hz**；首发通信基线为 **WebSocket over TLS**，序列化采用 **Protocol Buffers + 高频字段紧凑编码**。这些是压测起点，不是未经测量的容量承诺。
3. 初期部署为 **阿里云 ECS 单机**，后续按房间横向扩展；首发原则上不部署 Godot Headless 生产实例。服务器不渲染、不加载 PNG/精灵、不运行 Blender/Godot。
4. 过渡期必须保持规则与 Godot 场景/渲染/UI/音效解耦、规则数据驱动、权威逻辑与网络传输解耦，并统一命令、事件、实体 ID、快照与 Tick 语义；不新增非必要 Godot 专属权威依赖。
5. P1 完成后单独立项 **Java 权威迁移专项**：评估、方案、二进制协议、规则一致性、30 Tick/15 Hz 验证、本地 Java 权威联机、性能/弱网/重连/压测；验证通过才部署 ECS，达到验收才逐步淘汰旧 Godot Headless。禁止未经验证删除当前可运行联机系统。

## 3. P1 过渡决策（TRANSITIONAL / LEGACY）

- 批准临时保留：现有 Godot Headless 权威模拟、Spring Boot 控制面、ENet/UDP、20 Tick/s、4V4 Legacy、断线重连与本地 LAN。
- 不立即迁 Java、不部署 ECS、不搭公网服务器、不强制把 20 Tick/s 改成 30 Tick/s、不同时维护两套完整模拟内核。
- 保留现有联机、重连、LAN 代码与测试；旧 4V4 的 8 人/8 席位、地图与协议仅为 Legacy 回归，不进入新版 3V3 正式玩法、匹配、容量承诺或发布门禁。
- ADR-0014 中的 `20 Tick/s × 90 秒 = 1800 Tick` 是 P1 过渡参数；未来 30 Tick/s 下的宽限换算属于迁移专项，不在 M0 改动。

## 4. 不做什么

- 不在 M0 修改游戏/后端代码、协议、内容包、Catalog Hash、simulation_version、阈值或现网/本地 LAN 入口。
- 不把当前 P1 的 20 Tick/s、ENet/UDP、Godot Headless 写成最终目标，也不把目标 Java/WSS/Protobuf 写成已上线。
- 不因目标迁移而删除仍被 P1 使用的旧系统或历史 ADR。

## 5. 影响范围与兼容性

- 模块：`backend/spring-app`、Godot Headless 过渡服务、协议/回放/控制面边界与未来 `game-simulation` 模块。
- 内容 Schema/地图：配置必须可跨语言复用；旧内容包 0.2.1 冻结为 Legacy，不随本 ADR 迁移。
- 迁移：P1 完成后另立专项；旧回放、旧协议与旧 LAN 证据保留版本标识和兼容说明，不强行转换。
- 验收：目标架构以 Java 权威内核规则一致性、30 Tick/15 Hz 本地联机、性能/弱网/重连/压测报告及“旧系统仅在新系统验收后淘汰”为门槛；M0 只完成治理文档。

## 6. UNSET

具体吞吐、网络带宽、房间承载数、增量快照最终频率、GC 调优、Redis/PostgreSQL 拓扑、ECS 实例规格、Java/Netty/Spring Boot 依赖版本与迁移排期均为 `UNSET`，登记于 [UNSET_REGISTER](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)。ADR-0014 方案 C 的断线行为继续有效，但其 4V4 语境由 ADR-0016 部分替代。

## 7. 备选方案与取舍

P1 立即迁移 Java/30 Tick、在 P1 长期并行维护 Godot Headless 与 Java 两套完整权威内核、以及立即部署阿里云 ECS/把 Godot Headless 作为首发生产实例，均未采用。保留现有 P1 运行系统，待 P1 后单独立项迁移专项并验证通过，再部署 ECS 和逐步替换旧系统。

## 8. 风险与影响

主要风险是目标架构与当前实现被混写、未经压测承诺容量、提前迁移造成联机回归或双内核漂移。通过 TARGET/TRANSITIONAL/LEGACY 标签、P1 后迁移门槛、保留现有测试与被验证前不删除旧系统控制影响；吞吐、快照频率、GC 与 ECS 规格保持 UNSET。

## 9. 回滚 / 未采用方案边界

不改变当前运行系统，因此不存在运行时代码回滚；未采用即刻迁移、双内核并行和提前部署 ECS。若未来迁移专项未达标，保留 Godot Headless/ENet/20 Tick 过渡系统，不部署 ECS，不把目标栈写成已上线。
