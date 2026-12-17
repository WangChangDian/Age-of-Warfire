# 烽火纪元当前状态

> 更新时间：2026-12-17
> 本文件是项目当前基线、产物、设备安装状态、验收事实和待办的**单一事实源**。其他文档只保留规范、命令或历史快照，不再复制当前包/设备状态。
> 原始证据统一保留在本机 `~/.warfire/smoke/`，本文件只记录可核对的路径与结论，不复制长日志。历史归档见 [docs/archive/INDEX.md](archive/INDEX.md)。

## 1. 当前基线

| 项目 | 当前值 |
|---|---|
| UI/UX Sprint 代码基线 | 阶段 1–5 已提交至 `904bce3945f14b9cb9fd2e219e499ff0209b757d`；阶段 6 只补桌面证据与文档收口，不改内容包、协议、阈值、权威模拟或构建预设 |
| 架构 | Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）；[ADR-0013](adr/0013-godot-complete-client.md) |
| 内容包 | `core.base` 版本 `0.2.1` |
| Catalog Hash | `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913` |
| `simulation_version` | `0.1.3` |
| 网络协议 | `protocol_version = 1`（[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)） |
| 开发包标识 | Android/iOS 均为 `com.warfire.game`、`0.1.0 (1)`；正式 applicationId / Bundle ID 未配置 |
| 当前架构待批准项 | [ADR-0014](adr/0014-disconnect-timeout-policy.md) 为提议、待项目负责人批准；批准前保持当前实现 |

## 2. 主要本机归档包

以下路径均为 `game/godot/build/` 下的本机归档产物（已被仓库忽略，不提交 Git）；SHA-256 已在 2026-12-17 复核。

| 平台/用途 | 本机归档路径 | SHA-256 | 状态与说明 |
|---|---|---|---|
| Android 0.2.1 单机 Debug | `game/godot/build/android/lobby-20261215-173501/Warfire.apk` | `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3` | 历史归档；缺 `android.permission.INTERNET`，仅可单机，不可联机 |
| Android LAN Debug（当前设备安装） | `game/godot/build/android/lan-20261216-224343/Warfire.apk` | `9900d3cdc6bea137918bc42038795ee44ba666c521a9695dc880af9f8fce09a9` | 当前 LAN 包；01:51 复核时两台在线 Android 的 `base.apk` 哈希与此一致；含 `INTERNET` 权限 |
| iOS 0.2.1 Debug QA 基线 | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` | `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7` | 历史 Debug 自动 QA 基线；不含本地网络权限描述 |
| iOS LAN Debug QA（1V1 联调归档） | `game/godot/build/ios/lan-20261216-135901/Warfire.ipa` | `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54` | 保留归档；含 `NSLocalNetworkUsageDescription`；真实 LAN 1V1 自动注入证据使用该包 |
| iOS LAN Debug QA（最新代码包） | `game/godot/build/ios/lan-20261216-224256/Warfire.ipa` | `3d01cee167c02f47cebd552b63134056310ead813a1af0f3193fb23356e654e2` | 保留归档；用于 2026-12-16 三真机 + 5 本机 UI 4V4 尝试；该尝试未完成、未通过 |
| iOS Release 配置 QA（当前设备安装） | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa` | `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0` | Xcode Release 配置 + Development 签名 QA 包，**不是正式发布包**；2026-12-17 已 fresh uninstall 后恢复安装到 iPhone 11 并冷启动至正常大厅 |

补充历史包：Android 上一版 LAN 归档 `game/godot/build/android/lan-20261216-140000/Warfire.apk`（SHA-256 `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`）保留本机，已被 `224343` 包取代，不作为当前安装。

## 3. 当前设备与运行状态（2026-12-17 实测）

| 设备 | 系统 | 当前安装 | 实测状态与证据 |
|---|---|---|---|
| Xiaomi `25019PNF3C`（adb `e0ca50c3`） | Android 17 / API 37 | `com.warfire.game` 0.1.0 (1)；`base.apk` SHA-256 `9900d3cd…ea9`，与 Android LAN `224343` 包一致 | 01:51 与 02:17 复核均在线；01:51 清理 PID `12799`，02:17 再次出现 PID `24232` 后已再次 `force-stop`，最终无 Warfire 进程。未卸载 LAN APK；证据 `~/.warfire/smoke/p2p3-device-state-closeout-20261217/FINAL_STATE.md` |
| Xiaomi `22081281AC`（adb `581a52db`） | Android 14 / API 34 | `com.warfire.game` 0.1.0 (1)；`base.apk` SHA-256 `9900d3cd…ea9`，与 Android LAN `224343` 包一致（01:51 在线实测） | 01:51 无 Warfire 进程；02:17 最终复核时设备已不在线，不猜测当前连接；未卸载 LAN APK；证据同上 |
| iPhone 11（UDID `00008030-0009203A263B402E`） | iOS 27.2.1（Build `24B156`） | `com.warfire.game` 0.1.0 (1)；`release-qa-20261215-232751/Warfire.ipa` | 2026-12-17 fresh uninstall 后安装 Release QA `0dae65cc…`；无 QA 环境变量冷启动到正常大厅（PID `8042`；截图 SHA-256 `6b3ddf4a4b2f894119b751a420dad072da2e787ab5c8024247b6cb29771a32d9`，1792×828，无“退出 App”按钮）；证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261217/EVIDENCE.md` |

- 本机残留端口检查：2026-12-17 02:17 最终复核 `8080`、`18112`、`18020–18040` 无 TCP 监听，三真机 final 尝试的本机进程已清理；证据 `~/.warfire/smoke/p2p3-device-state-closeout-20261217/final-state-after-reclean.txt`。
- 恢复前 iPhone 大厅存在 Debug 专属“退出 App”按钮，说明当时不是 Release QA 行为；未声称已核实该旧包的 IPA 哈希。恢复后截图与 2026-12-16 Release QA 归档截图一致。

## 4. 阶段能力摘要

| 阶段/能力 | 当前结论 |
|---|---|
| P0/P1 单机与四时代 | Godot 完整客户端已覆盖 Boot 大厅、Battle、Replay、单机 AI 和四时代链路；`ai.normal` 为标准四时代主线，`ai.easy`/`ai.hard` 为已冻结的低压力/早期决战档位。P1 完整收官仍因真实手指、raw 双指、小屏“更多”等人工项未勾选 |
| P2/P3 联机大厅、控制面、房间、Battle 重连 | 游客会话、房间创建/加入/准备/开始、Join Ticket、Ready 门禁、视野快照、Battle 鲜票重连、`RESYNC_RESPONSE`、退出/销毁清理已实现；1 台 iPhone 11 + 桌面真实 LAN 1V1 自动注入通过；1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动 4V4 LAN 通过（不是 8 台物理设备） |
| P2-D 资料与战绩 | 控制面比赛详情/我的战绩接口、严格 DTO 校验、昵称会话同步、联机大厅“资料 / 战绩”面板已实现并通过真实后端桌面联调 |
| 本地弱网代理 | `tools/udp_fault_proxy.py` + `tools/run_weak_network_smoke.sh` 已接入固定延迟/抖动/丢包/重复包回归；仅代表本机回环，不代表真机弱网 |
| Android `INTERNET` 权限修复 | 当前 Android LAN 包 `224343` 已含 `android.permission.INTERNET` 并由构建脚本校验；历史单机包 `lobby-20261215-173501` 缺该权限，不可用于联机 |
| 地图席位容量修复 | 房间/后端/UI 按地图出生点容量校验 1V1–4V4；十字路仅 1V1，大战前线支持 1–4V4，超限返回 `MAP_SLOTS_UNSUPPORTED` |
| P4 回放 | 本地回放加载、播放/暂停、倍速、Seek、基础 Replay UI 已实现；兼容规则与未完成限制见 §7 |
| ADR-0014 | 仍为提议、待项目负责人批准；当前仅实现 1800 Tick（20 Tick/s × 90 秒）重连窗口，超窗后拒绝重连但保留席位/实体至比赛结束，无 AI 托管、判负或席位释放 |
| UI/UX 体验升级 | 已建立 [UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md) 与 [AUDIO_GUIDELINES.md](art/AUDIO_GUIDELINES.md) 契约；阶段 1–4 的共享主题、主大厅、联机大厅/房间/资料战绩、战斗 HUD/上下文栏/覆盖层与回放界面重构已完成；阶段 5 已补统一原创矢量图标清单、音频总线/设置/后台恢复接口与 27 个事件 ID（未提交外部音频文件）。阶段 6 桌面截图、最终 `tools/ci.sh` 快速门禁、字体/链接/SHA 校验与边界记录见 `~/.warfire/smoke/ui-ux-sprint-20261217/EVIDENCE.md`；本轮未跑 `tools/ci.sh --full`，新视觉、音频与触控的真机/真实手指验收仍待项目负责人完成 |
| UI/UX 深化批次（2026-12-17） | 阶段 1–5 已完成：准备层难度去重与战斗 HUD 重排；AudioManager 播放池/持久静音、真实设置面板与 28 个项目原创 WAV；操作卡组抽屉与全局微动效；原创 SVG→PNG 美术管线（`temperate_v1`）与地形/资源接入；阶段 5 扩展至 48 帧，新增主基地/住房/兵营 3 态（normal/damaged/constructing）、农民/剑士/弓箭手基础状态与 `vfx.melee_hit`，接入权威状态/事件驱动的命中/远程箭矢/死亡/建成/升级脉冲及 low/`reduce_motion` 降级，其余建筑/单位保留程序化回退。1280×720/960×540 截图、Art Pipeline 681、Battle Integration 150 等相关回归与最终 `tools/ci.sh` 快速门禁通过；证据 `~/.warfire/smoke/ui-ux-next-20261217/`（日志 `logs/final-ci-quick.log`）；未跑 `tools/ci.sh --full`，新视觉真机验收未完成 |

## 5. 已完成证据索引（本机路径）

- P1 iOS 0.2.1 Debug 自动 QA：`~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`
- iOS Release 配置 QA 门禁自动验证：`~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`
- P2/P3 真实 LAN 1V1（iPhone 11 + 桌面）：`~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`
- P3 4V4 LAN（1 台 iPhone 11 + 7 个本机 UI 驱动，非 8 台物理设备）：`~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`
- 本机 UDP 弱网代理回归：`~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`
- 资料/战绩/真实后端桌面联调：`~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`
- 2026-12-17 iPhone 恢复安装 Release QA 并冷启动大厅：`~/.warfire/smoke/p2p3-ios-restore-release-qa-20261217/EVIDENCE.md`
- 2026-12-17 Android 设备状态与进程清理：`~/.warfire/smoke/p2p3-device-state-closeout-20261217/EVIDENCE.md`
- 最近一次完整门禁（2026-12-16 阶段 4）：`~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`；本轮治理不重跑 `tools/ci.sh --full`
- UI/UX 体验升级 Sprint（2026-12-17，桌面截图 + 最终快速门禁，不含真机）：`~/.warfire/smoke/ui-ux-sprint-20261217/EVIDENCE.md`
- UI/UX 深化批次（2026-12-17，阶段 1–5 桌面截图、回归与最终快速门禁，不含真机）：`~/.warfire/smoke/ui-ux-next-20261217/EVIDENCE.md`

## 6. 项目负责人人工验收反馈（2026-12-17）

**来源：项目负责人人工反馈，不是 Codex 自动测试。** 反馈未提供具体设备序列号或包哈希，因此只记录行为结论，不绑定到某一构建包：

- Android 与 iOS 的退出确认弹窗正常，点击确定后进程正式退出。
- iOS 通过系统手势退出并重新打开未见异常。

边界：不将上述反馈扩展为 iOS Release QA 隐藏“退出 App”按钮已人工通过，也不替代其它包或后续新包的验收。iOS Release 隐藏“退出 App”按钮目前仍只有自动验证；旧包人工记录不替代新包。

## 7. 未完成、待人工与已知降级项

- **最新三真机 4V4 尝试未收口**：`~/.warfire/smoke/p2p3-4v4-three-devices-20261216-final/` 无最终 `EVIDENCE.md`，不得写成通过。attempt-5 已到达 8 人房间并进入 Battle，但未完成三台物理设备命令确认、重连和退出校验（本机记录显示等待 `physical_commands_verified` 超时）；该目录保留本机证据。其状态从“阻塞项”降级为已知待办/可选验收，不阻塞后续功能开发。残留测试栈进程已清理，`8080`/`18112`/`18020–18040` 无监听。
- **8 台物理设备 4V4**未验收；当前 `p2p3-4v4-lan-20261216` 是 1 台 iPhone 11 + 7 个本机 UI 驱动，不是 8 台物理设备。
- **Android 真机 LAN 最新状态**：两台 Android 设备已安装最新 LAN APK（01:51 均在线核对；02:17 最终复核时 `581a52db` 离线、`e0ca50c3` 在线且已清理进程），但本轮没有启动新的联机测试；历史 Android LAN 联调仍受 Wi-Fi 未关联/安装安全验证环境影响，不能写成 Android 真机 LAN 通过。
- **真机弱网矩阵**：仅完成本机 UDP 回环代理；真实弱网、带宽、拥塞控制和多真机矩阵未验收。
- **iOS Release QA 真实手指系统手势退出**：尚未人工确认；自动验证不能替代。P1 的 raw 双指硬件、小屏/大字号“更多”等人工项仍未确认。
- **P4 回放当前限制**：加载时校验 `simulation_version`、内容版本、Catalog Hash、地图和 Roster，不匹配拒绝并提示 `re-record required`，不做静默迁移；当前没有旧版兼容运行时。自动检查点覆盖 `match_start`、`age_researched:*`、`building_completed:*`、`main_base_destroyed`、`match_end`（暂无单位死亡或固定 Tick 间隔检查点）；`seek_to_tick()` 当前从 Tick 0 重建，尚无 Keyframe 快照缓存/索引。远程 Match 只登记 `SERVER_LOCAL` 回放元数据，`downloadAvailable=false`，文件未上传 OSS、不提供按 Match ID 下载。服务端 60 秒延迟观战流已完成，但观战 UI、OSS/CDN、带宽预算和真机观战尚未实现；Replay UI 真实手指触控仍待人工确认。
- **4V4 同时退出日志噪声**：历史 4V4 记录到 ENet `Unable to send packet on channel 0, max channels: 0`；不影响已记录的 8 人流程，但尚无修复后复测证据，列为后续广播清理项。
- **ADR-0014 待批准**：批准前不得实现或描述 AI 托管、判负、席位释放为已生效。
- **正式发布**：正式 Android applicationId / iOS Bundle ID、Distribution 签名、商店资料和正式发布包均未开始。
- **UI/UX 深化边界**：真机新视觉排版、safe area、触控/双指缩放、后台音频恢复与真实扬声器/耳机/蓝牙听感未验收；阶段 2 已补 28 个项目原创程序化 WAV 和真实设置面板，但音频资产仍需项目负责人真机听感验收。阶段 4–5 已完成原创程序化矢量图集（`temperate_v1`、48 帧）的地形/资源、3 座建筑、3 个单位和基础 VFX 垂直切片；其余建筑/单位仍使用程序化回退，正式手绘/2.5D 资产、真机像素密度/性能验收均未完成。上述项目不得写成通过。
