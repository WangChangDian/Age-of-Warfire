# 烽火纪元当前状态

> 更新时间：2026-12-22（GOV-001 建立 docs/management 过程台账 + DEV-BASELINE 核验 OPPO/iPhone 已有包安装/启动现状；M1B-R2 技术收口经独立复核通过但项目负责人决定 U-D1=A 视觉方向不批准；M1B-R3/BLD-CAP 状态见 [docs/management/TASK_BOARD.md](management/TASK_BOARD.md)；仅文档/art_pipeline，未改产品代码/内容包）
> 本文件是项目当前基线、产物、设备安装状态、验收事实和待办的**单一事实源**。其他文档只保留规范、命令或历史快照，不再复制当前包/设备状态。
> 原始证据统一保留在本机 `~/.warfire/smoke/`，本文件只记录可核对的路径与结论，不复制长日志。历史归档见 [docs/archive/INDEX.md](archive/INDEX.md)。

## 1. 当前基线

| 项目 | 当前值 |
|---|---|
| 当前代码基线 | `0369aa87827779a92a21312ec803272aa37c8438`（最新产品代码提交；2026-12-18，已推送；视觉/音频第三批与 iOS Playback 修复基线） |
| 当前治理/文档基线 | M0 主治理提交 `855091e46ea16e1b3b6d5fa00fa9f8e640f75f2d`；M0.1 文档小修补 `d75ecd574d8afa5dadbc9938807e8d470d49a3b5`（2026-12-21；只改文档/ADR/Word/README/审计/SHA，不改代码/内容包/测试行为）；文件清单与校验见 [audit/M0_CHANGE_REPORT.md](烽火纪元美术与架构/audit/M0_CHANGE_REPORT.md)；M0 前仓库 HEAD 为 `a31f0335a7b7ac48f5db4f5f87cab68e564f8d4e` |
| 架构（分状态） | **CURRENT**：Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay，ADR-0013）；P1 过渡联机为 Godot Headless + Spring Boot 控制面 + ENet/UDP + 20 Tick/s（TRANSITIONAL）。**TARGET（未实现）**：Java 21 + Spring Boot 业务 + Netty + 纯 Java Simulation Core（ECS/DOD、Single Writer）、30 Tick/s/15 Hz 初始测试基线、WSS/TLS/Protobuf、阿里云 ECS 单机起步（ADR-0015） |
| 内容包 | `core.base` 版本 `0.2.1`（**LEGACY/冻结**，不改；旧三资源/旧地图/旧市场/农田仅兼容回归；TARGET 新规则集/新内容包独立版本，见 ADR-0017/0020） |
| Catalog Hash | `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913` |
| `simulation_version` | `0.1.3` |
| 网络协议 | `protocol_version = 1`（[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)） |
| 开发包标识 | Android/iOS 均为 `com.warfire.game`、`0.1.0 (1)`；正式 applicationId / Bundle ID 未配置 |
| 当前架构决策 | [ADR-0014](adr/0014-disconnect-timeout-policy.md) 方案 C 继续有效（4V4 背景部分被 ADR-0016 替代，20 Tick/1800 为 P1 过渡）；M0 新增 [ADR-0015–0024](adr/INDEX.md)：Java 目标/过渡、3V3/600 人口/800 实体与 4V4 Legacy、食物/黄金双资源/农田停用/贸易马车 UNSET、古埃及 P1、2.5D Blender、平面新地图、离线编辑器/分包、功能/确定性/非竞技统计、文档治理 |
| 2.5D Blender P0 技术验证 | 2026-12-21 M1A 环境检查 PASS（Blender 5.3.1 arm64 / Godot 4.8.stable.official.6b1d9928d；报告 `~/.warfire/smoke/m1-blender-env-20261221/ENVIRONMENT_REPORT.md`）+ M1B P0 技术原型提交 `0f3d8d3`；2026-12-22 M1B-R 视觉重做（随 `88c3cc4` 提交）：古埃及 Age I 村民改为体素融合连续皮肤 + 16 骨骼平滑权重与分层服饰/编篮/锄具（总高 1.805 世界单位≈141.5 px），城镇中心重构收分围墙/角楼/门楼/退台主厅/条纹遮阳棚/院落道具（总高 2.49，修复 Mask 渲染阴影污染）；**2026-12-22 M1B-R2 收口（状态 IN_REVIEW）**：收紧 Mask 阈值村民 `0.03–0.10`（112 帧实测 6.26%–9.95%，最大 `idle/NW/f3` 471/4732=9.954%）、城镇中心 `0.002–0.05`（实测 1.32%）；D-002 关闭（Godot 分别加载 High/Low beauty+mask 图集、应用 `team_tint.gdshader` 与队色，`QUALITY_TIER_CHECK` 由实际加载/尺寸/`cell_px=256/128`/`display_scale=1.0/2.0`/`filter` 声明计算，`05` 下半区真实显示局部队色）；D-005 关闭（`TREE_SORT_KEY_POSITION_CHECK`/`BUILDING_SORT_KEY_POSITION_CHECK` 仅 sort-key 位置检查，不冒充像素级遮挡断言）；截图拆分为 6 张 clean（`screenshots/01,01b,02,03,04,05`）与 5 张 annotated（`annotated/02,03,04,05,06`）；Validator 改实质校验并新增 5 个负向夹具与 `main.gd` 禁止硬编码 `atlas_loaded=true` 守卫；参考图按仓库真实 5 文件披露（仅 `egypt_town_center_a1` 本轮人工查看，无村民参考图，生成脚本未引用/嵌入）；previews 增加 M1B vs M1B-R 对比（仅评审）与 21×21 地表拼接检查；新证据目录 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/`（旧 `m1-p0-egypt-art-20261221` 目录只读保留，旧 M1B 二进制证据已被覆盖、无法恢复，仅剩 3 份 EVIDENCE 文本快照）。固定 Orthographic Yaw45° / Elev30° / 128×64 标定最大误差 0.000283 px、Godot `TileMapLayer`↔`WarfireMapProjection` 零偏差、8 方向切换 64/64、Eevee median 0.5995s / Cycles Metal median 2.0054s、Asset Validator 105/105 PASS（250 runtime files）、`test_art_pipeline.py` 通过、`tools/ci.sh` 快速门禁 PASS（未跑 `--full`）。**IN_REVIEW：P0 仅技术/视觉原型，视觉/风格仍待项目负责人确认；未批量生产、未冻结最终风格、未删除旧矢量回退，未改内容包/产品代码。** 证据 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`。**项目负责人决定 U-D1=A（2026-12-22）：M1B-R2 仅接受为“技术样张”，视觉方向不批准；D-007 八方向视角映射错误、D-008 P0 模型未按文档/提示词构造，转入 M1B-R3-A/B/C/D 按 A/B/C、ART_DIRECTION、P00–P15 重做。2026-12-22 M1B-R3-A（IN_REVIEW）已修正方向单一真源（config v2 `direction_table` + 真实投影校验 0.0°）并重做古埃及 Age I 村民（A-Pose、四动作 Idle8/Walk10/Gather8/Build8 全 8 方向、P01 视图 9 项、Mask 4.97%–9.88%、帧高 129–160 px、Validator v3 158/158、10 个负向夹具、Godot 方向切换 64/80/64/64 通过）；工作证据 `~/.warfire/smoke/m1b-r3-work-20261222/`，**M1B-R3-B（IN_REVIEW）已按 P03/B 重做城镇中心（去展示底座/太阳徽记、围墙内贴地院落地面、768×768/锚点(384,560)/front_axis local_+Y/5×5 视觉 footprint、独立阴影、P03 front/back/left/right/plan/breakdown/materials/team_mask_regions 视图与预览、Mask 1.42%、Validator v3 169/169、14 负向夹具；仍静态单态 normal）。** **M1B-R3-C（IN_REVIEW）已按 P06–P11/C 重做地表与自然/资源：3×512 无缝正俯视母版→96 张 128×64 等轴测瓦片（48 变体+45 连接+2 旧过渡+1 三地形交汇）、Godot 自动连接映射（TERRAIN_AUTOTILE_CHECK 529 cells 三角色连接均使用）、棕榈 2 变体、灌木/岩石/浆果/金矿重做 + 20 张正/侧/顶/材质视图、Validator v3 287/287、16 负向夹具。** 07 指南针/三档缩放/最终全量证据待 M1B-R3-D/E。** 过程台账见 [docs/management/TASK_BOARD.md](management/TASK_BOARD.md)、[DEFECT_REGISTER.md](management/DEFECT_REGISTER.md)、[REVIEW_LOG.md](management/REVIEW_LOG.md)、[DECISIONS.md](management/DECISIONS.md) |
| 当前目标基线（TARGET） | A v1.5 / B v1.5 / C v1.2 + ADR-0015–0024；不把目标计划写成已实现；C6 核心按钮常驻未确认（UNSET） |

## 2. 主要本机归档包

以下路径均为 `game/godot/build/` 下的本机归档产物（已被仓库忽略，不提交 Git）；SHA-256 已在 2026-12-18 复核。

| 平台/用途 | 本机归档路径 | SHA-256 | 状态与说明 |
|---|---|---|---|
| Android 0.2.1 单机 Debug | `game/godot/build/android/lobby-20261215-173501/Warfire.apk` | `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3` | 历史归档；缺 `android.permission.INTERNET`，仅可单机，不可联机 |
| Android LAN Debug（历史归档，非当前安装） | `game/godot/build/android/lan-20261216-224343/Warfire.apk` | `9900d3cdc6bea137918bc42038795ee44ba666c521a9695dc880af9f8fce09a9` | 曾用于 2026-12-16 LAN 联调；当时 Xiaomi 已更新为 `875c004` 测试包，OPPO 当时未连接未复查；现已被后续 stage 包替换 |
| Android Debug（UI/UX 深化阶段 5，历史归档） | `game/godot/build/android/uiux-next-20261217-124000/Warfire.apk` | `e8236308b36266f0009b0b1e202d124e4a9348dc5e5d524fce418bd66ec3e497` | 独立 Godot Debug App，含 `INTERNET`；曾于 2026-12-17 安装并冷启动确认到 Xiaomi `e0ca50c3` 与 OPPO PFVM10；后被 `875c004` 与后续阶段包替换，OPPO 当前状态未复查 |
| Android Debug（视觉/音频第二批，历史归档） | `game/godot/build/android/uiux-batch2-20261217-151235/Warfire.apk` | `a666e08770d93e81c4e88d734e4c12f22e4fe3a564a6c4bb9029903519011678` | 从 `875c004` 构建，含 `INTERNET`、arm64 运行时与游戏资源；2026-12-17 15:14 曾增量安装并冷启动到 Xiaomi `e0ca50c3` 大厅，设备内 `base.apk` 哈希一致；已被 2026-12-18 阶段 1 包替换 |
| Android Debug（第三批阶段 1，当前 Xiaomi/OPPO 测试包） | `game/godot/build/android/uiux-third-batch1-20261218-005702/Warfire.apk` | `24695bc6d4b558d3a4c43c59222d305d1f5495718c6b8bb1de2ef7375d0e0fd8` | 从阶段 1 代码提交 `a02d463` 构建，含 `INTERNET`、arm64 运行时与 2048×2048/173 帧美术资源；2026-12-18 增量安装到 Xiaomi `e0ca50c3`，设备内 `base.apk` 哈希一致并冷启动成功；项目负责人随后在该安装包上反馈 Android 端测试未发现问题（人工体验，非 Codex 自动验收）；2026-12-22 DEV-BASELINE 增量安装到 OPPO PFVM10 并冷启动成功（设备内 base.apk 哈希一致，Boot 大厅 v0.1.0）；证据 `~/.warfire/smoke/device-install-third-batch-20261218-005702/EVIDENCE.md`、`~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md` |
| iOS 0.2.1 Debug QA 基线 | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` | `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7` | 历史 Debug 自动 QA 基线；不含本地网络权限描述 |
| iOS LAN Debug QA（1V1 联调归档） | `game/godot/build/ios/lan-20261216-135901/Warfire.ipa` | `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54` | 保留归档；含 `NSLocalNetworkUsageDescription`；真实 LAN 1V1 自动注入证据使用该包 |
| iOS LAN Debug QA（最新代码包） | `game/godot/build/ios/lan-20261216-224256/Warfire.ipa` | `3d01cee167c02f47cebd552b63134056310ead813a1af0f3193fb23356e654e2` | 保留归档；用于 2026-12-16 三真机 + 5 本机 UI 4V4 尝试；该尝试未完成、未通过 |
| iOS Debug QA（UI/UX 深化阶段 5，历史归档） | `game/godot/build/ios/uiux-next-local-20261217-124000/Warfire.ipa` | `efe8e6710a3f21ccb08c0090f6fa5b23c9e70eae3e78719441b8ff5c8f1b002a` | Xcode Debug + Godot debug，Development 签名，不含 `NSLocalNetworkUsageDescription`；曾于 2026-12-17 fresh uninstall 后安装到 iPhone 11；已被 `875c004` 测试包替换 |
| iOS Debug QA（local-only，视觉/音频第二批，历史归档） | `game/godot/build/ios/uiux-batch2-local-20261217-151235/Warfire.ipa` | `857b240c560f6d931c336a9b7a2ca324bf30cdff72ccd6a4cd9c418e20c5496a` | 从 `875c004` 构建，Xcode Debug + Godot debug，Development Profile `WarfireGame_Development_iPhone11`，arm64，不含 `NSLocalNetworkUsageDescription`；2026-12-17 15:16 曾 fresh uninstall 后安装到 iPhone 11；已被阶段 1 + iOS 音频修复包替换 |
| iOS Debug QA（local-only，阶段 1 + iOS 音频修复，当前 iPhone 测试包） | `game/godot/build/ios/uiux-third-batch1-local-20261218-012846/Warfire.ipa` | `90647834fb3ddaf720328f4a7a2774b1f81992ac3928267c17fc7d6e0ea2cb72` | 从阶段 1 代码 + iOS Playback 音频会话修复构建；Xcode Debug + Godot debug，Development Profile `WarfireGame_Development_iPhone11`，`com.warfire.game` `0.1.0 (1)`，arm64，不含 `NSLocalNetworkUsageDescription`；2026-12-18 fresh uninstall 后安装到 iPhone 11 并启动；修复前后真机诊断见 `~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md` |
| iOS Release 配置 QA（历史归档，已从当前 iPhone 替换） | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa` | `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0` | Xcode Release 配置 + Development 签名 QA 包，**不是正式发布包**；2026-12-17 曾被恢复安装，随后依次由 `uiux-next` 与 `uiux-batch2`（`875c004`）Debug QA fresh uninstall 替换；归档与旧证据保留 |

补充历史包：Android 上一版 LAN 归档 `game/godot/build/android/lan-20261216-140000/Warfire.apk`（SHA-256 `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`）保留本机，已被 `224343` 包取代，不作为当前安装。

## 3. 当前设备与运行状态（2026-12-22 DEV-BASELINE 复核）

| 设备 | 系统 | 当前安装 | 实测状态与证据 |
|---|---|---|---|
| Xiaomi `25019PNF3C`（adb `e0ca50c3`） | Android 17 / API 37 | `com.warfire.game` `0.1.0 (1)`；`uiux-third-batch1-20261218-005702/Warfire.apk`，设备内 `base.apk` SHA-256 与构建包一致（`24695bc6…0fd8`） | 2026-12-18 01:00 增量安装成功，冷启动成功（PID `31910`；`topResumedActivity=com.warfire.game/com.godot.game.GodotAppLauncher`）；项目负责人随后在该包上反馈 Android 端测试未发现问题（人工体验，非 Codex 自动验收）。安装/冷启动证据 `~/.warfire/smoke/device-install-third-batch-20261218-005702/EVIDENCE.md`。**2026-12-22 DEV-BASELINE：本轮未连接（`adb devices -l` 未列出 `e0ca50c3`），当前安装状态未复核、不猜测。** |
| Xiaomi `22081281AC`（adb `581a52db`） | Android 14 / API 34 | 当前正式交付包安装与连接未复查（不猜测） | 2026-12-17 视觉/音频第三批阶段 0 期间用于 Android 诊断包与 AudioTrack 根因验证：修复前系统 AudioTrack 持续全零，修复后 QOA 大厅/UI 点击主总线与系统 AudioTrack 均非零；诊断 flag 已从设备移除。诊断包仅用于根因与回归验证，不替代正式交付包。2026-12-17 01:51 旧 LAN 安装仅作历史；2026-12-22 DEV-BASELINE 亦未连接（`adb devices -l` 未列出）；当前正式包安装/在线状态未复查，不猜测。证据 `~/.warfire/smoke/task1-audio-silence-20261217/EVIDENCE.md` |
| OPPO `PFVM10`（adb `ONUCBAGQTWQGGIJB`） | Android 12 / API 31（构建 `PFVM10_11_C.29`） | `com.warfire.game` `0.1.0 (1)`；`uiux-third-batch1-20261218-005702/Warfire.apk`，设备内 `base.apk` SHA-256 与仓库 APK 一致（`24695bc6…0fd8`） | **2026-12-22 DEV-BASELINE 复核**：安装前设备内 `base.apk` SHA-256 为 `e8236308…e497`（对应历史 `uiux-next-20261217-124000/Warfire.apk`，lastUpdateTime 2026-12-17 12:45:03）；本轮 `adb -s ONUCBAGQTWQGGIJB install -r` 增量安装成功（`Install command complete in 1965 ms`，未清用户数据），安装后 `lastUpdateTime=2026-12-22 03:13:43`、设备内 `base.apk` 哈希与仓库 APK 一致；`am start -W` 冷启动成功（`Status: ok`、`LaunchState: COLD`、`TotalTime: 2516 ms`，PID `28309`，`mResumedActivity=com.warfire.game/com.godot.game.GodotAppLauncher`）；设备截图 `~/.warfire/smoke/device-baseline-20261222/android/oppo_pfvm10_launch_20261222.png` 显示 Boot 大厅 v0.1.0；logcat 无 `FATAL EXCEPTION`（仅有系统/驱动 `OpenGLRenderer: fbcNotifyFrameComplete / fbcNotifyNoRender` 警告，应用未崩溃）。证据 `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`。**仅自动安装/冷启动现状核验，不是产品级 QA 或人工验收。** |
| iPhone 11（UDID `00008030-0009203A263B402E`） | iOS 27.2.1（Build `24B156`，`iPhone12,1`） | `com.warfire.game` `0.1.0 (1)`；`uiux-third-batch1-local-20261218-012846/Warfire.ipa`（local-only Debug QA，SHA-256 `90647834…cb72`） | 2026-12-18 fresh uninstall 后安装并正常启动（进程 PID `8699`）；旧包诊断为主总线非零但 iOS 会话为 Ambient（`0`），修复包确认 `ios_session_category=3`（Playback）、CoreAudio 48000 Hz、主总线捕获 16339/16384 帧非零/峰值 `0.2048`。真实人工听感不以自动日志替代；证据 `~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md`。**2026-12-22 DEV-BASELINE 复核**：`idevice_id -l` 列出该 UDID，`xcrun devicectl list devices` 为 `available (paired)`；`device info apps` 显示 `Warfire` `com.warfire.game` `0.1.0` `1`；用仓库已有 IPA 执行 `xcrun devicectl device install app` 成功（未重签名、未清数据），`xcrun devicectl device process launch` 成功（PID `11245`，路径 `.../Warfire.app/Warfire`）；`xcrun devicectl device capture screenshot` 截图 `~/.warfire/smoke/device-baseline-20261222/ios/iphone11_launch_20261222.png` 显示 Boot 大厅 v0.1.0（`idevicescreenshot` 因 screenshotr 服务不可用失败，已改用 devicectl）。证据 `~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`。**仅自动安装/启动现状核验，不是产品级 QA 或人工验收。** |

- 本节严格区分“安装/冷启动确认”与“人工验收通过”：2026-12-18 Xiaomi `e0ca50c3` 已安装阶段 1 APK 并完成冷启动，项目负责人随后反馈 Android 端测试未发现问题；iPhone 11 已安装阶段 1 + iOS Playback 音频修复包并完成冷启动、主总线与音频会话诊断；OPPO 最近未连接，`581a52db` 仅完成第三批阶段 0 诊断包与 AudioTrack 根因验证，不等同于正式交付包安装复查；自动化日志、内部主总线捕获与安装确认均不替代项目负责人主观听感/真实手指验收。
- `581a52db` 曾用于 Android 诊断包与 AudioTrack 根因验证，诊断 flag 已移除；诊断包不替代正式交付包，当前正式包安装与连接未复查则不猜测。其旧 LAN 安装记录仅作历史。`p2p3-ios-restore-release-qa-20261217/` 记录的是已被替换的旧 Release QA 安装，旧包证据不能当作当前 Debug QA 或 Release 隐藏策略的新包验证。
- **2026-12-22 DEV-BASELINE 口径**：仅核验已连接真机（OPPO PFVM10、iPhone 11）对仓库已有测试包的安装/冷启动/进程/大厅首屏现状，Xiaomi `e0ca50c3` 本轮未连接如实记录；未重新打包、未改签名、未清空用户数据，未做对局/联机/音频听感/真实手指/性能测试。仅自动安装/启动事实，不写成“产品级 QA 通过”，过程台账见 [docs/management/TASK_BOARD.md](management/TASK_BOARD.md) 与 [DEFECT_REGISTER.md](management/DEFECT_REGISTER.md)（D-012 已核验待复核）。
- 本机残留端口检查（历史清理记录）：2026-12-17 02:17 最终复核 `8080`、`18112`、`18020–18040` 无 TCP 监听，三真机 final 尝试的本机进程已清理；证据 `~/.warfire/smoke/p2p3-device-state-closeout-20261217/final-state-after-reclean.txt`。

## 4. 阶段能力摘要

| 阶段/能力 | 当前结论 |
|---|---|
| P0/P1 单机与四时代 | Godot 完整客户端已覆盖 Boot 大厅、Battle、Replay、单机 AI 和四时代链路；`ai.normal` 为标准四时代主线，`ai.easy`/`ai.hard` 为已冻结的低压力/早期决战档位。P1 完整收官仍因真实手指、raw 双指、小屏“更多”等人工项未勾选 |
| M1A/M1B 2.5D Blender P0 美术技术验证 | 本机环境检查与 P0 古埃及样张/坐标验证完成：`tools/art_pipeline/` 支撑标准相机/三点光、单资产/动作/方向/批量渲染、Atlas/Manifest、Validator 与隔离 Godot 4.8 原型；M1B-R2 收紧 Mask 阈值（村民 0.03–0.10 实测 6.26%–9.95%，城镇中心 0.002–0.05 实测 1.32%）、关闭 D-002/D-005、拆分 6 张 clean + 5 张 annotated 真实截图、Validator 105/105（含 5 个负向夹具与真实加载/队色像素检查）、`test_art_pipeline.py` 通过；1280×720 代表性场景 Eevee median 0.5995s / Cycles Metal median 2.0054s；`TileMapLayer`↔`WarfireMapProjection` 映射误差 0.0、8 方向切换 64/64。样张/截图均为 P0 PROVISIONAL；技术收口经独立复核通过，但项目负责人决定 **U-D1=A 视觉方向不批准**（仅接受为技术样张），M1B-R3 将按 A/B/C、ART_DIRECTION、P00–P15 修正八方向映射（D-007）并重做 P0 模型与交付视图（D-008）；未批量生产、未改正式内容包/Schema/协议，未配置 LFS（U-D2 暂缓）。证据 `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`；台账 [docs/management/TASK_BOARD.md](management/TASK_BOARD.md) |
| P2/P3 联机大厅、控制面、房间、Battle 重连 | 游客会话、房间创建/加入/准备/开始、Join Ticket、Ready 门禁、视野快照、Battle 鲜票重连、`RESYNC_RESPONSE`、退出/销毁清理已实现；1 台 iPhone 11 + 桌面真实 LAN 1V1 自动注入通过；1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动 4V4 LAN 通过（不是 8 台物理设备） |
| P2-D 资料与战绩 | 控制面比赛详情/我的战绩接口、严格 DTO 校验、昵称会话同步、联机大厅“资料 / 战绩”面板已实现并通过真实后端桌面联调 |
| 本地弱网代理 | `tools/udp_fault_proxy.py` + `tools/run_weak_network_smoke.sh` 已接入固定延迟/抖动/丢包/重复包回归；仅代表本机回环，不代表真机弱网 |
| Android `INTERNET` 权限修复 | 当前 Android LAN 包 `224343` 已含 `android.permission.INTERNET` 并由构建脚本校验；历史单机包 `lobby-20261215-173501` 缺该权限，不可用于联机 |
| 地图席位容量修复 | 房间/后端/UI 按地图出生点容量校验 1V1–4V4；十字路仅 1V1，大战前线支持 1–4V4，超限返回 `MAP_SLOTS_UNSUPPORTED` |
| P4 回放 | 本地回放加载、播放/暂停、倍速、Seek、基础 Replay UI 已实现；兼容规则与未完成限制见 §7 |
| ADR-0014 | 已批准（2026-12-17，方案 C：保留至比赛结束）：1800 Tick（20 Tick/s × 90 秒）宽限内允许鲜票重连；超窗后拒绝本人重连但保留席位、单位、建筑、主基地、资源与队列至比赛结束；无 AI 托管、判负或席位释放，已接受/已排队命令继续执行，未确认命令不重放 |
| UI/UX 体验升级 | 已建立 [UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md) 与 [AUDIO_GUIDELINES.md](art/AUDIO_GUIDELINES.md) 契约；阶段 1–4 的共享主题、主大厅、联机大厅/房间/资料战绩、战斗 HUD/上下文栏/覆盖层与回放界面重构已完成；阶段 5 已补统一原创矢量图标清单、音频总线/设置/后台恢复接口与 27 个事件 ID（未提交外部音频文件）。阶段 6 桌面截图、最终 `tools/ci.sh` 快速门禁、字体/链接/SHA 校验与边界记录见 `~/.warfire/smoke/ui-ux-sprint-20261217/EVIDENCE.md`；本轮未跑 `tools/ci.sh --full`，新视觉、音频与触控的真机/真实手指验收仍待项目负责人完成 |
| UI/UX 深化批次（2026-12-17） | 阶段 1–5 已完成：准备层难度去重与战斗 HUD 重排；AudioManager 播放池/持久静音、真实设置面板与 28 个项目原创 WAV；操作卡组抽屉与全局微动效；原创 SVG→PNG 美术管线（`temperate_v1`）与地形/资源接入；阶段 5 扩展至 48 帧并接入权威状态/事件驱动的命中、远程箭矢、死亡、建成/升级脉冲及 low/`reduce_motion` 降级。第二批收口（提交 `875c004`）把图集扩至 2048×1024/101 帧，补齐 tower/stable/siege_workshop 三态、spearman/light_cavalry/heavy_cavalry/siege_ram、农民/剑士/弓箭手 3 帧序列与 5 个关键 VFX；地形格线与重复渐变已弱化；音频为 28 个原创 WAV（2 条 16 秒循环、6 组确定性音高/增益变化、`warfire_audio_mix_v2` 峰值/响度校准），设置滑杆改为拖动预览、拖动结束或关闭保存；战斗/回放退出会停止 ambient 循环；单位标签最多 24 个并做确定性避让，未选中面板压缩至 64/72 逻辑高度。定向回归、最终 `tools/ci.sh` 快速门禁与 1280×720/960×540 可见窗口截图归档 `~/.warfire/smoke/ui-ux-batch2-20261217/`；已从 `875c004` 构建并安装测试包到 Xiaomi `e0ca50c3` 与 iPhone 11，OPPO 未连接。旧批次证据 `~/.warfire/smoke/ui-ux-next-20261217/` 保留。未跑 `tools/ci.sh --full`，真机新视觉/音频人工验收未完成 |
| 音频无声根因修复（2026-12-17，第三批阶段 0） | 定位 Android 导出模板首次播放时 `WarfireAudioPool` 挂接 `SceneTree.root` 失败并被静态缓存为孤儿节点，导致 28 个音频资源与 UI/战斗/环境事件全部无法进入场景树；修复为仅在池有效入树时复用、首次挂到活动调用上下文并在下一帧安全重挂到根节点，统一编辑器/导出 ResourceLoader 加载路径并保留 QOA（A/B 证明 PCM 非根因）。新增安全 `WARFIRE_AUDIO_DIAG`（仅 Debug flag/环境变量、非每帧、无秘密）与设置“当前输出”状态自证、孤立池恢复/主总线非零输出/PCK 导出探针测试；Audio Manager 796、Lobby 144、Battle Integration 165、Replay UI 19、导出探针 243 通过。Android `581a52db` 修复前为全零 `AudioTrack`，修复后 QOA 大厅循环/UI 点击 `playing=true`、主总线 0.35 秒捕获 15360 帧中 15312 非零（峰值 0.0854）且系统 `AudioTrack` 为 `[fine] z:0`、maxAmplitude 245–255；真机听感仍留最终阶段人工确认。证据 `~/.warfire/smoke/task1-audio-silence-20261217/EVIDENCE.md`。 |
| iOS 音频会话修复（2026-12-18） | 旧 iOS 包使用 `AVAudioSessionCategoryAmbient`（`session_category=0`，在 Ring/Silent 开关下会被系统静音），而引擎内部主总线捕获已为非零；据此将 `audio/general/ios/session_category` 设为 `3`（Playback）并保持 `mix_with_others=false`，同时在显式诊断开关下补充安全 JSONL 文件输出 `user://warfire_audio_diag.jsonl` 与 iOS 会话/驱动字段（不含密钥）。修复前诊断 15316/15360 帧非零、峰值 0.124，修复后 16339/16384 帧非零、峰值 0.2048（CoreAudio 48000 Hz）；Audio Manager 842、Lobby 147 与 `tools/ci.sh` 快速门禁通过；证据 `~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md`。 |
| 视觉/音频第三批阶段 2（2026-12-17） | `lobby_music`/`battle_ambient` 升级为 32.0 秒分层无缝循环（705600 帧，首尾样本差 24/65，峰值 -13.98 dBFS，RMS -27.82/-26.00 dBFS）；28 个原创 WAV/29 个稳定事件 ID 不变，`warfire_audio_mix_v3` 记录 ceiling/SFX 峰值窗口/RMS/32 秒循环/seam 门槛与 headroom；确定性变化组扩至 9 组，27 个 SFX/UI 事件均有调用路径，回放 Seek 完成使用 `audio.ui.toast`。Audio Manager 835、Lobby 144、Battle Integration 165、Replay UI 19、导出 PCK 探针 250 与 1280×720/960×540 设置面板截图通过（`~/.warfire/smoke/ui-ux-third-batch-20261217/stage2/`）；真机听感/长循环接缝/后台恢复仍待最终阶段人工确认 |
| 视觉/音频第三批阶段 3（2026-12-17，历史基线） | 修复 `BattlefieldView` 同级高优先级标签避让（移除强制重叠回退；8 选中剑士、zoom=1.72、`candidates=13/drawn=11/overlaps=0`，1280×720 与 960×540 一致）并修复 Boot 背景旗帜自交多边形 `Invalid polygon data`；三档画质与 `reduce_motion` 覆盖地形/资源/单位序列/建筑/VFX，Art Pipeline 1843 与 Battle Integration 168 checks；阶段 3 当时 2048×1024/101 帧图集桌面加载 14.32/13.49 ms、地形预构建 102.14/120.08 ms、30 帧平均 7.50/8.12 ms、静态内存监视 144.34/146.00 MB、未压缩估算 8 MiB（当前图集已扩至 2048×2048/173 帧，见下一行）；双分辨率 11 张×2 全量桌面截图归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/`，真机/真实手指与真机性能仍未验收 |
| 视觉/音频第三批阶段 1（2026-12-18，补齐） | `temperate_v1` 图集扩至 **2048×2048、16×16 槽位、173 帧**（PNG SHA-256 `f682916f357202e38c4daee3976efd6e77fae660f53018700935212f4b7e92d4`）：6 建筑三态 18 帧；7 单位共 36 个动画组（`idle`/`move`/`attack` 3 帧、`hit`/`death` 2 帧、农民 `gather` 3 帧，合计 94 帧）；两主题地形 28 帧、3 资源 normal/depleted/low 9 帧、装饰/自然 9 帧、关键 VFX 15 帧；低画质与 `reduce_motion` 降级不变，不修改内容包/地图逻辑/权威规则。Art Pipeline 3932、Battle Integration 243、Lobby 147、UI Theme 261、Safe Area 9、Input Gesture 62、Replay UI 19 checks 通过；1280×720/960×540 各 22 张桌面截图归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/`。阶段 1 收口时未重打 APK/IPA；后续双端构建与真机状态见 §2/§3，不将自动安装写成人工验收 |

第三批收口口径：`69d2eca` 已交付阶段 0、ADR-0014 方案 C、阶段 2、阶段 3；上一轮任务清单漏列阶段 1，本轮补齐后视觉/音频第三批完整收口，不改写历史提交。

## 5. 已完成证据索引（本机路径）

- DEV-BASELINE 已连接真机现状核验（OPPO PFVM10 / iPhone 11 已有包安装与冷启动，Xiaomi 未连接；仅自动现状核验，非产品级 QA）：`~/.warfire/smoke/device-baseline-20261222/EVIDENCE.md`（SHA-256 `62a9c57d241e6698fa21261bd585918c2ce1b510c31a3a4b96d406c04230881f`）
- 项目管理过程台账（GOV-001，IN_REVIEW）：[docs/management/README.md](management/README.md)、[TASK_BOARD.md](management/TASK_BOARD.md)、[DEFECT_REGISTER.md](management/DEFECT_REGISTER.md)、[REVIEW_LOG.md](management/REVIEW_LOG.md)、[DECISIONS.md](management/DECISIONS.md)
- M1A 本机 Blender/Godot/环境检查：`~/.warfire/smoke/m1-blender-env-20261221/ENVIRONMENT_REPORT.md`
- M1B-R2 P0 古埃及美术/坐标证据与校验收口（状态 IN_REVIEW；6 张 clean + 5 张 annotated 真实 Godot 4.8 截图、Validator 105/105、5 个负向夹具、参考图披露、M1B vs M1B-R 对比与地表拼接预览）：`~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`
- 旧 M1B 证据目录 `~/.warfire/smoke/m1-p0-egypt-art-20261221/` 只读保留：旧 M1B 二进制证据已被覆盖且无法恢复，仅剩 `EVIDENCE.md`、`EVIDENCE_20261221_initial.md`、`EVIDENCE_20261222_pre_final.md` 三份文本快照（历史记录，不作为当前证据）。
- P1 iOS 0.2.1 Debug 自动 QA：`~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`
- iOS Release 配置 QA 门禁自动验证：`~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`
- P2/P3 真实 LAN 1V1（iPhone 11 + 桌面）：`~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`
- P3 4V4 LAN（1 台 iPhone 11 + 7 个本机 UI 驱动，非 8 台物理设备）：`~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`
- 本机 UDP 弱网代理回归：`~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`
- 资料/战绩/真实后端桌面联调：`~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`
- 历史：2026-12-17 iPhone 恢复安装旧 Release QA 并冷启动大厅（现已被 `uiux-next` Debug QA 替换）：`~/.warfire/smoke/p2p3-ios-restore-release-qa-20261217/EVIDENCE.md`
- 2026-12-17 上一批包安装与冷启动确认（Xiaomi `e0ca50c3` + iPhone 11，`7773dc6`，历史）：`~/.warfire/smoke/ui-ux-next-20261217/device-install-20261217/EVIDENCE.md`
- 2026-12-17 上一批包安装与冷启动确认（OPPO PFVM10，`7773dc6`，历史）：`~/.warfire/smoke/ui-ux-next-20261217/device-install-oppo-20261217/EVIDENCE.md`
- 2026-12-17 Android 设备状态与进程清理：`~/.warfire/smoke/p2p3-device-state-closeout-20261217/EVIDENCE.md`
- 最近一次完整门禁（2026-12-16 阶段 4）：`~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`；本轮治理不重跑 `tools/ci.sh --full`
- UI/UX 体验升级 Sprint（2026-12-17，桌面截图 + 最终快速门禁，不含真机）：`~/.warfire/smoke/ui-ux-sprint-20261217/EVIDENCE.md`
- UI/UX 深化批次（2026-12-17，阶段 1–5 桌面截图、回归与最终快速门禁，不含真机）：`~/.warfire/smoke/ui-ux-next-20261217/EVIDENCE.md`
- UI/UX 视觉/音频第二批收口（2026-12-17，阶段 0–3 桌面截图、定向回归、快速门禁与边界记录，不含真机）：`~/.warfire/smoke/ui-ux-batch2-20261217/EVIDENCE.md`
- UI/UX 视觉/音频第二批测试包构建与真机安装（2026-12-17，`875c004`，Xiaomi + iPhone 11 安装/冷启动确认）：`~/.warfire/smoke/ui-ux-batch2-20261217/device-install-20261217-151235/EVIDENCE.md`
- 视觉/音频第三批阶段 0 真机无声根因修复（2026-12-17，Android QOA/PCM A/B + 导出 PCK 探针 + 孤立池恢复证据）：`~/.warfire/smoke/task1-audio-silence-20261217/EVIDENCE.md`
- 视觉/音频第三批阶段 2 音频正式化（2026-12-17，32 秒分层循环、mix v3、9 组确定性变化、27 个 SFX 调用点审计、导出 PCK 探针与 1280×720/960×540 设置面板截图）：`~/.warfire/smoke/ui-ux-third-batch-20261217/stage2/EVIDENCE.md`
- 视觉/音频第三批阶段 3 可读性/画质/视觉归档（2026-12-17，同级标签避让、Boot 旗帜修复、三档画质与 reduce_motion 矩阵、双分辨率 22 张桌面截图与历史 101 帧性能观测）：`~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/EVIDENCE.md`
- 视觉/音频第三批阶段 1 全量正式美术资产（2026-12-18，173 帧/36 动画组、两主题地形、全建筑三态、15 VFX、槽位边界与双分辨率各 22 张桌面截图）：`~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/EVIDENCE.md`
- 视觉/音频第三批总证据汇总（阶段 0、1、2、3 完整收口、边界与最终人工验收清单）：`~/.warfire/smoke/ui-ux-third-batch-20261217/EVIDENCE.md`
- 2026-12-18 阶段 1 双端真机安装与冷启动（Xiaomi `e0ca50c3` / iPhone 11）：`~/.warfire/smoke/device-install-third-batch-20261218-005702/EVIDENCE.md`
- 2026-12-18 iOS 真机无声诊断与 Playback 会话修复（修复前后诊断、构建、安装与快速门禁）：`~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md`

## 6. 项目负责人人工验收反馈（2026-12-17）

**来源：项目负责人人工反馈，不是 Codex 自动测试。** 反馈未提供具体设备序列号或包哈希，因此只记录行为结论，不绑定到某一构建包：

- Android 与 iOS 的退出确认弹窗正常，点击确定后进程正式退出。
- iOS 通过系统手势退出并重新打开未见异常。

边界：不将上述反馈扩展为 iOS Release QA 隐藏“退出 App”按钮已人工通过，也不替代其它包或后续新包的验收。iOS Release 隐藏“退出 App”按钮目前仍只有自动验证；旧包人工记录不替代新包。

## 7. 未完成、待人工与已知降级项

- **最新三真机 4V4 尝试未收口**：`~/.warfire/smoke/p2p3-4v4-three-devices-20261216-final/` 无最终 `EVIDENCE.md`，不得写成通过。attempt-5 已到达 8 人房间并进入 Battle，但未完成三台物理设备命令确认、重连和退出校验（本机记录显示等待 `physical_commands_verified` 超时）；该目录保留本机证据。其状态从“阻塞项”降级为已知待办/可选验收，不阻塞后续功能开发。残留测试栈进程已清理，`8080`/`18112`/`18020–18040` 无监听。
- **8 台物理设备 4V4**未验收；当前 `p2p3-4v4-lan-20261216` 是 1 台 iPhone 11 + 7 个本机 UI 驱动，不是 8 台物理设备。
- **Android 真机 LAN 历史状态**：2026-12-17 01:51 两台 Android 曾在线安装旧 LAN `224343` 包；`e0ca50c3` 与 OPPO PFVM10 已更新为 `uiux-next` Debug 包；`581a52db` 用于阶段 0 Android 诊断包与 AudioTrack 根因验证，诊断 flag 已移除，诊断包不替代正式交付包，当前正式包安装未复查则不猜测；未启动新的联机测试，历史 LAN 联调仍受 Wi-Fi 未关联/安装安全验证环境影响，不能写成 Android 真机 LAN 通过。
- **真机弱网矩阵**：仅完成本机 UDP 回环代理；真实弱网、带宽、拥塞控制和多真机矩阵未验收。
- **iOS Release QA 隐藏退出按钮与系统手势**：历史 Release QA 自动策略通过，但真实手指系统手势退出尚未人工确认；当前 iPhone 已 fresh uninstall 替换为 local-only Debug QA 包，不能把 Debug QA 大厅“退出 App”按钮或旧 Release 证据当作当前包的 Release 策略验证。P1 的 raw 双指硬件、小屏/大字号“更多”等人工项仍未确认。
- **P4 回放当前限制**：加载时校验 `simulation_version`、内容版本、Catalog Hash、地图和 Roster，不匹配拒绝并提示 `re-record required`，不做静默迁移；当前没有旧版兼容运行时。自动检查点覆盖 `match_start`、`age_researched:*`、`building_completed:*`、`main_base_destroyed`、`match_end`（暂无单位死亡或固定 Tick 间隔检查点）；`seek_to_tick()` 当前从 Tick 0 重建，尚无 Keyframe 快照缓存/索引。远程 Match 只登记 `SERVER_LOCAL` 回放元数据，`downloadAvailable=false`，文件未上传 OSS、不提供按 Match ID 下载。服务端 60 秒延迟观战流已完成，但观战 UI、OSS/CDN、带宽预算和真机观战尚未实现；Replay UI 真实手指触控仍待人工确认。
- **4V4 同时退出日志噪声**：历史 4V4 记录到 ENet `Unable to send packet on channel 0, max channels: 0`；不影响已记录的 8 人流程，但尚无修复后复测证据，列为后续广播清理项。
- **ADR-0014 已批准（方案 C：保留至比赛结束）**：超窗只拒绝本人重连，席位/实体/队列保留至比赛结束；不启用 AI 托管、判负、席位释放或中途替补，已接受/已排队命令继续执行，未确认命令不重放；未修改权威规则代码，仅冻结决策并同步文档与回归断言。
- **正式发布**：正式 Android applicationId / iOS Bundle ID、Distribution 签名、商店资料和正式发布包均未开始。
- **UI/UX 深化边界**：真机新视觉排版、safe area、触控/双指缩放、后台音频恢复与真实扬声器/耳机/蓝牙听感未验收。第三批阶段 0 已修复真机音频池孤儿节点根因并在 Android 诊断包确认主总线/系统 `AudioTrack` 输出非零（`581a52db` 诊断 flag 已移除，诊断包不替代正式交付包），真机主观听感仍留最终阶段确认。阶段 2 音频为 28 个项目原创程序化 WAV、29 个稳定事件 ID（2 条 32 秒分层无缝循环、9 组确定性音高/增益变化、`warfire_audio_mix_v3` 峰值/RMS/seam 校准），真机主观听感、长循环接缝与后台恢复听感仍待最终阶段人工确认；第二批 16 秒/v2 保留为历史。阶段 3 已修复同级选中标签强制重叠与 Boot 旗帜多边形绘制错误，其 2048×1024/101 帧桌面加载 14.32/13.49 ms、地形预构建 102.14/120.08 ms 与 22 张截图保留为历史基线。本轮阶段 1 已将 `temperate_v1` 正式原创程序化矢量/轻写实卡通资产补齐至 **2048×2048/173 帧**：6 建筑三态、7 单位 36 个动画组（`idle`/`move`/`attack` 3 帧、`hit`/`death` 2 帧、农民 `gather` 3 帧）、两套主题 28 地形、9 资源（含耗尽/low）、9 装饰/自然与 15 VFX；Art Pipeline 3932、Battle Integration 243 等通过，1280×720/960×540 各 22 张桌面截图归档。第三批阶段 0、1、2、3 至此完整收口；低画质仍回退单帧/简化帧，`reduce_motion` 保持静态反馈，真机像素密度、动画观感、VFX 并发与性能仍待最终人工验收。阶段 1 完成后已于 2026-12-18 从当前代码重打 Debug QA：Android 阶段 1 APK 已安装 Xiaomi `e0ca50c3`，项目负责人反馈 Android 端测试未发现问题；iPhone 11 已安装含 iOS Playback 音频会话修复的 local-only Debug QA 并完成冷启动与引擎内部音频诊断；§2/§3 已记录当前安装与证据路径，自动日志和主总线捕获不替代项目负责人主观听感确认。
- **M1B P0 2.5D 古埃及美术原型（2026-12-21 初版，2026-12-22 M1B-R 重做 / M1B-R2 收口）**：技术验证完成（标定误差 <0.0003 px、Godot 映射 0.0、Validator 105/105、Eevee median 0.5995s / Cycles Metal median 2.0054s）；M1B-R 已将村民改为体素融合连续皮肤 + 16 骨骼平滑权重与分层服饰/工具，城镇中心重构收分围墙/角楼/门楼/退台主厅/条纹遮阳棚/院落道具并修复门旗 Mask 阴影污染；M1B-R2 收紧 Mask 阈值（村民 0.03–0.10 实测 6.26%–9.95%，城镇中心 0.002–0.05 实测 1.32%）、关闭 D-002（真实 High/Low 图集加载、shader 队色与真实计算日志）与 D-005（仅 sort-key 位置检查，非像素遮挡断言）、拆分 clean/annotated 截图并补齐参考图披露与负向校验夹具。技术收口经独立复核通过但项目负责人决定 **U-D1=A 视觉方向不批准**（仅接受为技术样张；M1B-R3 按 A/B/C/ART_DIRECTION/P00–P15 修正视角方向 D-007 并重做 P0 模型与视图 D-008）：程序化低模仍是 P0 样张，城镇中心仅静态单态、Idle/Walk 仍为简化循环，风格/比例/队色区/过渡与最终帧率仍待项目负责人查看实际 clean/annotated Godot 截图与预览后确认；未批量生产、未进入正式内容/玩法/资源规则，未替换 `temperate_v1`，未配置 Git LFS。旧 M1B 证据目录仅剩 3 份 EVIDENCE 文本快照，旧二进制证据已被覆盖且无法恢复。
