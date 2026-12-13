# 烽火纪元（Age of Warfire）

移动端 2D 即时战略游戏。当前完成 **P1 单机核心垂直切片**，并打通 **P2 1V1 双人权威网络**：同一 `Battle.tscn` 默认本地 AI，检测联机会话后切换为 Headless Snapshot/Command；Spring Boot 已完成 Room、开局、票据与地图 Catalog 门禁。

## 当前进度

- [x] v1.4 规范、Schema、模板与 ADR 入库
- [x] 开发环境准备与真机 smoke 验证（见 `docs/ENVIRONMENT.md`）
- [x] Godot 4.8 最小工程与启动场景
- [x] uni-app x 蒸汽模式 App 外壳
- [x] Android 原生宿主嵌入 Godot（AAR）
- [x] iOS Xcode 工程与设备 arm64 构建
- [x] iOS 真机签名、安装与启动（`com.warfire.game`）
- [x] Godot P0 调试 EXIT 按钮
- [x] iOS 触控与 EXIT 人工确认
- [x] iOS 前后台恢复（进程保持，音频中断/恢复）
- [ ] iOS uni-app x 正式宿主返回大厅
- [x] GodotRuntime UTS 插件与 Android AAR 依赖
- [x] GodotRuntime Android 自定义基座云打包
- [x] GodotRuntime 自定义基座真机启动与 `LAUNCHED` 验证
- [x] GodotRuntime Android v1：launch/close/pause/resume/事件队列与 Debug QA
- [x] Android 应用级 runtime store：进程重建后事件重放、持久 launch 计数、上一局状态恢复
- [x] P0-A 本地 QA 基座：5 轮 pause/resume、10 次启动/退出、ProcessPhoenix 返回、60 秒 bridgeCallCount=18
- [ ] P0-A 官方 `versionCode=13` 自定义基座重打与最终证据复跑（等待 HBuilderX 云打包额度）
- [ ] uni-app x `native-view` 内嵌（P0 后优化）
- [x] P1 确定性 Simulation、固定 Tick 与状态 Hash 基线
- [x] 第一张 1V1 原型地图、资源采集与 AI 对手
- [x] 住房、兵营、箭塔、五个战斗/经济单位原型
- [x] 时代二、改良工具、文明被动和主基地胜负
- [x] 比赛时限、主基地/生命比例/军事价值裁决与平局
- [x] iPhone 真机时限结算结果层验证
- [x] FormationProfile 稳定目标槽位、服务端单位占格容量与生产队列取消/退款
- [x] 单机暂停/后台自动暂停与轻松/标准/强硬 AI 难度
- [x] AI 难度本地持久化设置
- [x] iOS 真机可玩界面与中文 UI 字体子集
- [x] Battle/Replay 刘海与底部系统手势安全区适配
- [x] 单位/建筑短标签、阵营旗帜、受击提示与战斗射线反馈
- [x] 1–4 快捷编队、命令目标标记、兵种角色提示与可滚动上下文操作栏
- [x] Android 返回键命令取消/暂停语义、暂停/结算退出入口与持久集结点旗帜
- [x] 建造预览越界/阻挡/占用/解锁细分诊断与真机中文截图
- [x] 研究/升时代失败细分反馈与研究期间按钮禁用
- [x] 集结点服务端权限/完工状态校验与未完工真机提示
- [x] 中文 UI 字体清单/哈希固化与离线校验，最新 iOS 编队状态真机 QA 通过
- [x] Android 模拟器真实触控：选择农民、点击资源并完成采集交付
- [x] P2 Headless ENet Server 基线：身份绑定命令、视野过滤快照与重连 RESYNC
- [x] HMAC 短时 Join Ticket：Spring Boot 签发、Godot 验证、nonce 防重放与重连换票
- [ ] P1 完整验收：回放一致性、全量触控验收、性能与平衡冻结
- [x] Spring Boot 4.2 控制面骨架、Flyway 基线与 `warfire_dev` 连接
- [x] Room 创建/加入/离开/准备/开始、自动分队、房主转移和双人 Match
- [x] 开局自动生成 Match/Roster，并为每名玩家签发独立短时 Join Ticket
- [x] Headless Trusted Roster：票据 UUID → Simulation Player/Team，拒绝越权命令
- [x] `MATCH_READY` 开局门控、Battle Snapshot Applier 与手机 UI Remote 模式
- [x] Spring Boot API 票据 → Headless 双客户端完整链路 Smoke
- [x] 私有 Game Server Agent：端口池、进程启动、状态/停止与 Room Start 接入
- [x] P3 4V4 Headless 基线：64×64 地图、8 出生点、8 客户端和 Backend 4V4 全链路
- [x] Match Result 内部回调：结局、参与者结果和 Room 状态落库
- [x] P4 本地回放基础设施：命令回放、Seek、倍速、播放/暂停与 Replay 场景
- [x] iPhone 11 回放 UI 自动 QA：播放推进、4× 倍速、Seek 与截图
- [x] P2/P3 应用期命令拒绝 `GAME_EVENT` 闭环与本地快速/全量质量门禁
- [x] Replay 元数据目录：Match End 回调记录格式、Hash、大小、时长与 READY 状态
- [x] 参与者回放元数据 API：200、非参与者 403、SERVER_LOCAL 不泄露文件路径
- [x] P4 Headless 延迟观战：SPECTATOR 票据、默认 60 秒延迟、完整双方视图与只读拒绝
- [x] 地图逻辑/表现/根三哈希工具与 Catalog 一致性门禁
- [ ] 多实例生产 Agent、4V4 多真机体验与 iOS D1/D2 联机

## 目录结构

```text
.
├── AGENTS.md                         # 项目宪法，所有任务必读
├── Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md
├── apps/
│   ├── mobile/                       # uni-app x 蒸汽模式 App 外壳
│   │   ├── pages/index/index.uvue
│   │   ├── manifest.json
│   │   ├── pages.json
│   │   ├── runtime/                  # 应用级 GodotRuntime 事件/状态 store
│   │   └── uni_modules/godot-runtime/ # UTS 启动桥接 + Godot AAR
│   └── native-smoke/
│       ├── android/                  # Android 原生宿主嵌入 smoke test
│       │   ├── app/
│       │   ├── gradlew
│       │   └── README.md
│       └── ios/                      # iOS 原生宿主 smoke test 说明
│           └── README.md
├── game/
│   └── godot/                        # Godot 4.8 客户端 / Headless 工程
│       ├── project.godot
│       ├── scenes/game/Battle.tscn    # P1 可玩主场景
│       ├── scripts/simulation/        # 纯逻辑模拟层
│       ├── scripts/presentation/      # 地图/HUD/触控表现
│       ├── scripts/ai/                # P1 确定性命令式 AI
│       ├── scripts/native/            # GodotRuntime GDScript 客户端
│       ├── data/content_packs/core.base/
│       ├── assets/fonts/              # OFL 中文 UI 字体子集
│       ├── tests/                     # Headless 与场景集成测试
│       └── export_presets.cfg
├── docs/                             # 玩法、美术、地图、内容、Studio、测试规范
├── backend/spring-app/               # Spring Boot 业务控制面 + Flyway
├── tools/agent/game_server_agent.py  # 私有 Headless 进程 Agent
├── contracts/http-openapi.yaml       # REST 控制面契约
├── contracts/ios-export-options.plist # iOS Development 导出配置
├── game/godot/schemas/v1/            # JSON Schema Draft 2020-12
└── tools/                            # 内容、字体、网络与后端验证脚本
```

## 常用验证

```bash
# 快速质量门禁 / 全量质量门禁
tools/ci.sh
tools/ci.sh --full

# 字体清单与 Schema/模板
.venv/bin/python tools/build_ui_font_subset.py --check
.venv/bin/python tools/validate_content_templates.py
.venv/bin/python tools/build_content_pack.py game/godot/data/content_packs/core.base
.venv/bin/python tools/validate_content_pack.py game/godot/data/content_packs/core.base

# Godot 导入与启动场景
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --import
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_simulation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_formation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_movement_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_time_limit_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_user_settings_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_battle_integration_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_safe_area_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_protocol_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_join_ticket_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_network_snapshot_tests.gd
./tools/run_network_smoke.sh
./tools/run_network_roster_smoke.sh
./tools/run_network_spectator_smoke.sh
./tools/run_battle_network_smoke.sh
python3 tools/agent/test_game_server_agent.py
./tools/run_network_4v4_smoke.sh
./tools/run_battle_4v4_smoke.sh
./tools/run_backend_4v4_smoke.sh
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_replay_playback_tests.gd
./tools/run_backend_dev_smoke.sh
cd tools && python3 test_map_hashes.py && cd ..
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_ai_smoke.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --quit-after 120

# Godot Android debug APK
mkdir -p game/godot/build/android
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-debug "Android" game/godot/build/android/warfire-debug.apk

# Godot Android AAR（供原生宿主/uni-app x 接入）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-release "Android AAR" game/godot/build/android/warfire.aar

# Android 原生宿主 smoke
cd apps/native-smoke/android
./gradlew :app:installDebug

# Godot iOS Xcode 工程（路径不要以 / 结尾）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-debug "iOS" "$PWD/game/godot/build/ios/Warfire"
```

uni-app x 工程使用 HBuilderX 打开 `apps/mobile`，选择“运行到 Android/iOS 真机”。蒸汽模式已在 `manifest.json` 中开启。

> `uni_modules/godot-runtime` 含原生 AAR，必须使用 **自定义调试基座**（或正式云打包）运行，不能只用 HBuilderX 标准基座。

> Android 自定义基座使用 `com.warfire.mobile`，独立 Godot iOS 包使用 `com.warfire.game`；发版前需统一。

> 联机会话通过环境变量或已忽略的 `network_session.local.json` 注入。无配置时始终运行本地单机模式；短时 Join Ticket 禁止提交。

## 必读文档

- `AGENTS.md`：项目宪法与架构不变量
- `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`：总体技术蓝图
- `docs/INDEX.md`：按任务查找必读规范
- `docs/ENVIRONMENT.md`：开发机、工具链、远程依赖服务现状
- `docs/gameplay/GAMEPLAY_SPEC.md`、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`：进入玩法/输入开发前必读
