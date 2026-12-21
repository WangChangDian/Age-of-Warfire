# 烽火纪元（Age of Warfire）

移动端 2D 即时战略游戏。当前客户端是 **Godot 4.8 完整 App（Boot 大厅 + Battle + Replay）**（[ADR-0013](docs/adr/0013-godot-complete-client.md)），项目已接入 P1 单机/四时代、P2/P3 联机大厅/控制面/房间/Battle 重连、P2-D 资料战绩与本机局域网/弱网验证。

> **M0 架构治理基线（2026-12-21）：** 目标架构/设计以 [ADR 索引](docs/adr/INDEX.md) 与 [目标设计文档索引](docs/烽火纪元美术与架构/00_项目文档索引.md) 为准：[A v1.5 总体架构](docs/烽火纪元美术与架构/01_游戏总体架构与核心系统设计方案_v1.5.md)、[B v1.5 20 文明](docs/烽火纪元美术与架构/02_20大文明阵营详细设计方案_v1.5.md)、[C v1.2 地图](docs/烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md)、[冲突矩阵](docs/烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)、[UNSET 台账](docs/烽火纪元美术与架构/audit/UNSET_REGISTER.md)。
> **状态分层：** P1 当前实际实现仍为 Godot Headless 权威 + Spring Boot 控制面 + ENet/UDP + 20 Tick/s（TRANSITIONAL）；TARGET 为 Java 21 + Spring Boot + Netty + 纯 Java Simulation Core、30 Tick/s/15 Hz 初始测试基线、WSS/TLS/Protobuf、3V3（600 总人口设计基线、800 实体压力档）、食物/黄金双资源、古埃及 P1 与 2.5D Blender/平面新地图。目标不等于已实现；旧 4V4、旧三资源/市场/农田、旧地图与旧矢量保留 LEGACY/回归。

> 2026-12-15 架构调整：已移除 `uni-app x`、UTS、HBuilderX、DCloud 云/离线打包与 Engine-resident 宿主链。旧宿主实现与构建记录仅保留在 Git 历史和 [docs/archive/INDEX.md](docs/archive/INDEX.md) 中，不再属于当前产品路径或构建要求。

## 当前状态

当前基线、内容包/Catalog Hash、主要归档包 SHA、设备安装状态、自动与人工证据、未完成和降级项统一维护在 **[docs/STATUS.md](docs/STATUS.md)**，本 README 不重复维护这些易过期事实。

摘要（2026-12-17）：

- UI/UX 体验升级 Sprint 已完成阶段 1–5（代码基线 `904bce3`）：共享主题/组件、主大厅、联机大厅与房间、资料战绩、战斗 HUD、回放界面及音频基础接口均已落地；内容包 `0.2.1`、`simulation_version=0.1.3`、网络协议 `v1` 保持不变。阶段 6 的桌面验证与证据见 [docs/STATUS.md](docs/STATUS.md) 与 `~/.warfire/smoke/ui-ux-sprint-20261217/EVIDENCE.md`；架构为 Godot 完整客户端 App（ADR-0013），ADR-0014 已批准（方案 C：保留至比赛结束）。
- P2/P3 控制面、联机大厅/房间、Battle 鲜票重连、资料/战绩已实现；iPhone 11 + 桌面真实 LAN 1V1 与“1 台 iPhone 11 + 7 个本机 UI 驱动”的 4V4 LAN 自动验证有证据，但**不是 8 台物理设备**。最新三真机 + 5 本机 UI 的 4V4 尝试未收口，不算通过；该项已降级为已知待办/可选验收，不阻塞后续功能开发。
- 2026-12-17 项目负责人人工反馈已记录在 [docs/STATUS.md](docs/STATUS.md) §6：Android/iOS 退出确认弹窗及确认后进程退出正常，iOS 系统手势退出并重开正常。该记录是人工反馈而非 Codex 自动测试，不外推为 iOS Release 隐藏“退出 App”按钮或其它包已通过。
- 本机测试栈已清理，`8080`、`18112`、`18020–18040` 当前无监听；iPhone 11 已恢复安装归档 Release 配置 QA 包 `0dae65cc…` 并冷启动到正常大厅。Android 设备安装包核对和最终连接状态见 [docs/STATUS.md](docs/STATUS.md) §3。

## 当前能力

- **客户端**：Godot Boot 大厅、AI 难度选择与持久化、单机对战、四时代经济/科技/生产、Battle、Replay、用户设置；默认离线单人，进入“联机对战”才加载控制面客户端。
- **联机与控制面**：Godot 客户端 + Spring Boot 控制面 + Headless 权威模拟 + Game Server Agent；支持游客会话、房间创建/加入/准备/开始、Join Ticket、Ready 门禁、视野快照、Battle 重连与 `RESYNC_RESPONSE`。详细规范见 [NETWORK_AND_BACKEND.md](docs/testing/NETWORK_AND_BACKEND.md)。
- **资料与战绩**：控制面比赛详情/我的战绩接口、严格 DTO 校验、昵称会话同步及联机大厅“资料 / 战绩”面板。
- **回放与观战**：本地回放播放/暂停/1×–4×/Seek 与基础 Replay UI 已实现；服务端 60 秒延迟观战流已接入。跨版本兼容运行时、Keyframe Index、远程回放 OSS 下载、观战 UI 与分发仍未实现，限制见 [REGRESSION_TESTS.md](docs/testing/REGRESSION_TESTS.md) 与 [STATUS.md](docs/STATUS.md)。
- **不包含**：正式 Distribution 发布配置、8 台物理设备 4V4 验收、生产多实例 Agent、真机弱网/带宽矩阵。

## 目录结构

```text
game/godot/          Godot 4.8 完整客户端、场景、脚本、测试、内容包与 Schema
backend/spring-app/  账号/资料/房间/比赛目录等控制面（Spring Boot）
contracts/           HTTP OpenAPI 与 iOS 导出契约
docs/                规范、状态、测试、ADR、模板与归档索引
tools/               构建、校验、合规模拟、网络 Smoke 与文档辅助脚本
archive/             更早的蓝图原始快照（v1.2 / v1.3）
```

## 常用验证

按“小而准”的测试策略，普通任务执行相关单元测试 + 受影响集成测试，最多一次相关 Smoke，不默认每次跑全量门禁；分级规则见 [QUALITY_GATES.md](docs/testing/QUALITY_GATES.md)。

```bash
# 文档、链接与校验和
python3 tools/check_docs_links.py
python3 tools/verify_sha256sums.py

# 按任务选择的 Godot 测试（示例）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_lobby_tests.gd

# 按需完整汇总；高风险/发布候选使用
tools/ci.sh
tools/ci.sh --full
```

网络/后端 Smoke、弱网代理与 4V4/观战命令统一见 [NETWORK_AND_BACKEND.md](docs/testing/NETWORK_AND_BACKEND.md)；完整发布门禁见 [QUALITY_GATES.md](docs/testing/QUALITY_GATES.md)。

## 构建入口

- Android Debug/LAN：`./tools/build_android_debug_apk.sh [OUT_DIR]`；输出 `game/godot/build/android/.../Warfire.apk`，校验包名、版本、Debug 签名、ARM64 Godot 库、`android.permission.INTERNET` 与旧宿主残留。
- iOS Debug：`WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_debug_ipa.sh`；LAN 包使用 `WARFIRE_IOS_LOCAL_ONLY=0` 与显式输出目录。
- iOS Release 配置 QA：`WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh`；使用 Development 签名，**不是正式发布包**。

签名、Profile、安装/恢复和设备切换规则见 [docs/BUILD_SIGNING.md](docs/BUILD_SIGNING.md)；当前归档包与设备安装状态见 [docs/STATUS.md](docs/STATUS.md)。

## 联机会话与本地数据

- 联机后端地址通过 `WARFIRE_BACKEND_BASE_URL` 或忽略入库的 `user://backend_config.json` / `game/godot/backend.local.json` 配置；未配置时默认保持本地 AI 模式。
- 控制面游客会话保存于 `user://backend_session.json`；Battle 开局交接使用一次性 `user://network_session.json`，读取后立即消费，返回/结束时清理。
- 访问 Token、Join Ticket、`WARFIRE_JOIN_TICKET_SECRET`、`~/.warfire/dev.env` 不写入日志、不提交仓库；联机测试数据只保存在本机用户目录或 `~/.warfire/smoke/`。

## 必读文档

- [AGENTS.md](AGENTS.md)：项目宪法、架构不变量、工作流程与功能批次协同原则
- [Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md](Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md)：P1 过渡/Legacy 工程合同（已被 M0 治理标注；目标由 A/B/C + ADR-0015–0024 定义）
- [docs/adr/INDEX.md](docs/adr/INDEX.md)：已批准 ADR 与替代关系（0015–0024 覆盖服务器、人数、双资源、文明、2.5D、地图、编辑器、离线分包、测试治理）
- [docs/烽火纪元美术与架构/00_项目文档索引.md](docs/烽火纪元美术与架构/00_项目文档索引.md)：A/B/C、P00–P15、audit、archive 与 Word/图片入口
- [docs/INDEX.md](docs/INDEX.md)：按任务查找现行规范、状态、参考与历史归档
- [docs/STATUS.md](docs/STATUS.md)：当前状态唯一事实源
- [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md)：开发机、工具链与常用命令
- [docs/BUILD_SIGNING.md](docs/BUILD_SIGNING.md)：Android/iOS 构建、签名与设备恢复
- [docs/testing/QUALITY_GATES.md](docs/testing/QUALITY_GATES.md)：测试分层与质量门禁
- [docs/testing/REGRESSION_TESTS.md](docs/testing/REGRESSION_TESTS.md)：确定性、跨版本回归与回放限制
- [docs/testing/NETWORK_AND_BACKEND.md](docs/testing/NETWORK_AND_BACKEND.md)：联机、控制面与后端规范
- [docs/archive/INDEX.md](docs/archive/INDEX.md)：旧宿主、历史验收与历史环境/日志归档
