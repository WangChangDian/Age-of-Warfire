# QUALITY_GATES：内容与版本质量门禁

> **M0 状态（2026-12-21，TARGET / LEGACY）：** 本文保留当前门禁结构与 P1/Legacy 自动测试要求。TARGET 正式标准为 3V3（6 人）、600 人口设计基线、800 实体压力档；旧 4V4/8 人测试仅作 LEGACY 回归，不作为新版正式玩法/容量/发布门禁。发布门禁覆盖功能正确性、Schema/资源/规则一致、确定性、经济账本、性能/稳定/安全/漏洞、美术与用户确认；**不设文明/3V3 阵容胜率、强度排行、兵种互补评分门禁**（ADR-0023）。未确认参数见 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)，当前事实见 [STATUS.md](../STATUS.md)。

**级别：MUST**
**任何正式发布候选均必须执行完整发布门禁。**

## 1. 门禁层次

### Gate 0：工作区质量

- 格式、JSON 可解析、无重复 ID、无临时文件和本机路径。
- 规范文档/Schema/示例同步更新。
- 文件类型和 License 元数据完整。

### Gate 1：内容基础校验

- Schema、数值范围、枚举、单位。
- ID 唯一、依赖闭包、引用存在、无依赖环。
- 文件白名单、路径安全、资源尺寸、导入和哈希。
- Validator 本身正向/负向测试通过。

### Gate 2：领域逻辑测试

根据内容类型执行：

- 地图：坐标、阻挡、通行、资源站位、建筑区域、出生点、关键路径和公平性。
- 单位/建筑：Definition 加载、生产/成本、占地、移动/碰撞、攻击/生产流程。
- 技能/科技：触发、条件、目标、效果、叠加、冷却、确定性与预算。
- 美术/动画/VFX：资源缺失、锚点、状态绑定、缩放可读性和性能预览。

### Gate 3：模拟与影响回归

- 使用真实 Headless Simulation，不得用编辑器模拟逻辑冒充。
- 固定 Seed、固定命令序列和固定规则版本。
- 对受影响系统运行测试；影响关系不明时升级到完整回归。
- 核心 Simulation/Protocol/Effect Registry/Schema/地图投影改动触发完整系统回归。

### Gate 4：发布门禁

所有 Release 必须：

- Gate 0–3 通过；
- Android/iOS 逻辑 Content Catalog Hash 一致；
- TARGET 3V3（6 人）/600 总人口/800 实体压力档的功能、确定性、经济账本、性能/安全测试通过；观战、回放与重连兼容通过；旧 4V4/8 人仅作 LEGACY 回归，不作为新版发布门禁；
- 不设置也不发布文明/3V3 阵容胜率、强度排行或兵种互补评分门禁；
- 性能预算通过；
- 版本和内容快照锁定；
- 工件哈希和签名验证通过；
- 发布报告和授权清单完整；
- 关键平台构建完成，设备未验证项必须明确标记，不能伪报通过。

## 2. 任务默认测试策略（小而准、随任务走）

每个开发任务必须自带“针对性测试包”，由 Codex 主动执行并留下精简结果、失败摘要与日志路径：

- 改动相关单元测试；
- 受影响集成测试（如适用）；
- 最多一次相关冒烟测试（脚本/端到端 Smoke）；
- 不默认每次运行 `tools/ci.sh --full`。

| 任务类型 | 默认验证范围 |
|---|---|
| 纯文档/流程/状态治理 | 文档链接检查、`SHA256SUMS.txt` 校验、`git diff --check`；不跑完整 CI |
| 局部玩法、UI 或单模块改动 | 对应单元测试 + 受影响集成测试；最多一次相关 Smoke |
| 联机、后端、弱网相关改动 | fake transport/DTO/生命周期回归 + 受影响网络 Smoke；涉及后端时跑 Maven 目标测试；必要时跑本机弱网代理 |
| 跨模块/高风险：联机协议、权威模拟、平台生命周期、构建签名、内容版本、发布候选 | 针对性测试 + 受影响的完整链路门禁；发布候选执行 `tools/ci.sh --full` 并留下精简报告 |
| 平台原生/真机相关变更 | 构建脚本与产物校验；真机验证集中在里程碑或平台变更节点 |

真机与证据规则：

- 真机测试只安排在里程碑/平台相关变更节点，由项目负责人做必要体验验收；不要求项目负责人逐项手测，不反复执行长时间三设备以上测试马拉松。
- 自动场景、引擎内双触点、CoreDevice HID、ADB 注入与真实手指/硬件证据必须严格区分，不能互相替代。
- 无设备或未执行时必须写“未执行/待真机验证”，不得写成通过。

日志与状态同步：

- 测试日志只保留关键结果、失败摘要、产物与证据路径；不把整段日志复制到仓库或多份文档。
- 每个功能批次结束更新 `docs/STATUS.md`（当前事实）与 `docs/PROJECT_LOG.md`（简短摘要），不在多个文档重复累计测试计数。
- 主功能与必要联动项同批设计、同批实现、同批针对性测试与验收，避免板块互相等待和重复测试；具体协同工作方式见 [docs/INDEX.md](../INDEX.md) 与根目录 `AGENTS.md`。

## 3. 变更影响矩阵

| 变更类型 | 必跑测试 |
|---|---|
| 纯纹理替换 | 文件/导入/哈希、视觉预览、目标设备渲染 smoke test |
| 动画/音频/VFX 配置 | Schema/引用、预览、并发/性能、相关事件绑定 |
| 地图装饰变化 | 资源引用、固定 Seed、地图视觉和装饰排除区检查 |
| 地形/阻挡/导航变化 | 完整 Map Validator、寻路、出生与资源连通、对称/公平性（如适用） |
| 新地图 | 地图全量测试、标准模式/Headless 加载、地图性能和发布回归 |
| 单位/建筑变化 | Schema、成本/生产、碰撞/占地、寻路/战斗、受影响文明回归 |
| 时代/科技树/科技前置变化 | TechnologyTree Schema/负向图校验、Registry/Civ 引用、研究/升时代命令、AI 选择、UI 文案、回放 Hash |
| 四时代内容/生产解锁变化 | Age/TechnologyTree/ProductionProfile 引用、Age3/4 升级链路、建造菜单、AI 军事建筑、单位训练、回放 Hash |
| 新文明 | 文明插件门禁、AI/模拟测试、对战、观战、回放和全文明注册回归 |
| 新技能/Effect 参数 | 规则校验、确定性、效果单测、战斗模拟和性能预算 |
| 新 Trigger/Condition/Effect | L3 审核、Registry/Schema、权限/确定性/性能测试、跨文明完整回归 |
| Simulation/Protocol/Registry 改动 | 全部核心功能/确定性/经济账本回归、TARGET 3V3 口径、观战/重连/回放、性能与版本兼容；旧 4V4 仅 LEGACY 回归 |
| Godot 版本升级 | 插件 smoke、导入、Android/iOS 原生集成、构建、运行、性能和回放回归 |

## 4. 影响分析规则

Impact Analyzer 通过稳定 ID、Definition 引用、Pack 依赖和代码模块依赖构造影响图。测试计划记录被选中的测试和被跳过的测试及其理由。影响分析不完整或未建立映射时，不允许减少测试范围。

影响分析只能减少非发布期的重复测试；不能跳过基础 Schema/引用/文件安全检查，也不能跳过发布 Gate。

## 5. 豁免

ERROR 不允许豁免。WARNING 如需在 Release 保留，必须提交负责人批准、风险描述、受影响版本、回滚措施和到期版本，并写入报告。不能通过修改阈值让测试“自动变绿”。

## 6. 当前门禁执行方式（本地手动）

当前开发阶段**不依赖远端 CI**。正式门禁由开发者在本地手动执行并记录结果：

```bash
tools/ci.sh          # 按需快速汇总：内容、字体、Schema、核心 Godot 测试
tools/ci.sh --full   # 高风险/发布候选全量：快速汇总 + 功能/确定性/经济账本 + Maven + 弱网代理/重连/观战/Backend + 旧 4V4 Legacy 回归；不是日常任务默认动作
```

快速门禁至少执行：

- 内容包构建、模板/Schema 校验、内容包校验、`tools/check_p1d_age_budget.py --strict`；
- 内容包构建后 `git status --porcelain -- game/godot/data/content_packs` 必须为空，防止源文件与已提交 manifest/hash 漂移；
- `python tools/check_runtime_content_hash.py` 必须通过，legacy GodotRuntime Bridge 测试 fixture（若保留）必须和当前 `manifest.json.root_hash` 一致；
- `tools/build_ui_font_subset.py --check`；
- `GODOT_BIN=... python tools/verify_exported_audio_resources.py`：导出 Android PCK 并验证 28 个导入音频资源、29 个事件映射、音频池入树/恢复、循环与解码输出非零；可选 `--apk` 额外核对 APK 内的 28 个 `.wav.import` 与 28 个 imported sample；
- Simulation、Technology Tree、四时代闭环、Formation、Movement、Pathfinding、Combat Targeting、Input Gesture、Visibility、Time Limit、User Settings、Lobby、Safe Area、Battle UI、Grand Frontier、Replay、Protocol、Join Ticket、Snapshot Applier、命令事件路由，以及保留的 legacy GodotRuntime Launch Config fixture；
- AI 对 AI 固定场景必须同时跑 48×48 crossroads 与 64×64 grand frontier，并断言 `searches_per_tick < 2`、`deferred_per_tick < 0.1`、`deferred_ratio < 0.05`、Tick `p95 < 40ms`、`p99 < 50ms`、`max < 100ms`；输出路径请求/缓存/AStarGrid2D 目标搜索/32 请求 + 64 目标预算指标；
- 渲染性能必须在目标 Android 真机上用 `WARFIRE_RUNTIME_PROBE=1` + `WARFIRE_DRAW_PROBE=1` 记录 FPS、Tick Rate、模拟耗时、地形绘制和实体绘制；地形必须走静态纹理，不允许每帧重画全地图；
- `git diff --check`。

当前客户端为 Godot 完整 App（ADR-0013）。UTS/HBuilderX/DCloud 编译已经从 `tools/ci.sh` 和 `--full` 移除，不得再把旧脚本作为当前门禁。独立构建验证使用：

- Android：`tools/build_android_debug_apk.sh`，校验包名、versionCode、Debug 签名、ARM64 Godot 运行库和旧 uni-app/UTS 宿主标记；
- iOS：`tools/build_ios_debug_ipa.sh`，校验 codesign、Bundle ID、版本、旧宿主文件/符号以及可解包 IPA；
- 设备/模拟器可用时执行大厅 → 进入游戏 → 比赛内退出回大厅 → 再次进入新局 → 大厅退出 App 的人工或自动化验证；不可用时必须明确标记“未真机验证”。

Lobby 测试至少覆盖：启动停留大厅、不自动进入 Battle、标题/副标题/版本、三档 AI 难度持久化、当前音频输出状态/总静音自证、滑杆预览与关闭保存、进入 Battle、Back/准备层/暂停层/结算层退出返回大厅、退出时关闭网络、停止音频、恢复 `paused=false` 和音频总线未静音，以及大厅退出 App 二次确认的取消/Back/`ui_cancel`/确认按钮与平台策略。

Battle UI 网络与旧 4V4 Legacy Smoke 必须显式加载 `res://scenes/game/Battle.tscn`，不得依赖主场景自动进入 Battle；主场景 `Boot.tscn` 保持大厅并禁止 auto-enter。

本地 UDP 弱网 Smoke 使用 `tools/udp_fault_proxy.py` + `tools/run_weak_network_smoke.sh`，固定延迟/抖动/丢包/重复包参数，验证鲜票认证/重连与单次命令 ACK；结果仅代表本机回环测试工具，不代表多真机弱网、带宽限速或拥塞控制验收。

`apps/native-smoke/` 已从当前仓库移除，原完整目录仅保留在本机 `~/.warfire/archive/native-smoke-20261216/`；旧宿主说明已归档到 [docs/archive/legacy-hosts/](../archive/legacy-hosts/)，`game/godot/scripts/native/godot_runtime_bridge.gd` 仍仅作为兼容测试 fixture，不属于当前产品构建链或发布门禁。

没有实际执行 `tools/ci.sh` 或 `tools/ci.sh --full` 的任务，不得声称通过该模式；低风险任务按 §2 执行针对性测试包即可。发布候选必须保留本地全量门禁日志、Git Commit、设备证据和未验证项。

`tools/ci.sh` 是按需快速汇总入口，不是每个小任务的强制起点；`tools/ci.sh --full` 仅用于 §2 规定的高风险/发布候选场景，不作为日常开发默认动作。网络/本地弱网 Smoke、旧 4V4 LEGACY 回归、观战和 Backend Agent 用于防退化，不阻塞低风险小改动，也不作为“多真机联网/真机弱网已完成”的证据。

### 6.1 远端 CI 状态

- Gitee Go：**暂不配置，后置**。当前主远端是 Gitee，因此 push/PR 不会被远端自动阻断。
- GitHub Actions：仓库保留 `.github/workflows/quality-gates.yml` 和 `release-quality.yml` 作为未来 GitHub 镜像的可选备份定义，**不构成当前门禁，也不作为当前质量结论依据**。
- `release-quality.yml` 中的 `postgres:16`、`redis:7` 尚未与本地 PostgreSQL 16.15 / Redis 6.0.20 对齐；真正启用 GitHub 镜像时再统一版本和 Service 配置。
- 在远端 workflow 实际运行并留下可查询结果前，PR 快速门禁与发布全量门禁只能称为“本地手动门禁”。

## 7. 报告字段

`game_build_id`、Git Commit、Godot 版本、工具版本、Schema 版本、Pack ID/版本/哈希、地图 ID/版本/哈希、Simulation/Protocol 版本、设备/平台、测试集、通过/失败/跳过数、性能指标、失败日志、豁免记录和签名状态。
