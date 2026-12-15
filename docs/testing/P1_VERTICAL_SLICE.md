# P1 单机核心垂直切片

**状态：开发中，可体验版已完成第一轮闭环；P1 完整收官尚未勾选，验收边界见 `P1_ACCEPTANCE_REPORT.md`。**

## 1. 当前可玩范围

- 1V1 本地对局：玩家 1 为人类，玩家 2 为命令式 AI。
- 单机 1V1 主地图：`map.warfire_crossroads`；内容包同时提供 4V4 地图 `map.warfire_grand_frontier` 供回归与后续联机使用。食物、木材、黄金三类资源。
- 农民采集、资源交付、住房人口、主基地、兵营、箭塔、马厩与攻城工坊建造。
- 农民、剑士、长枪兵、弓箭手、轻骑兵、重装骑兵、攻城槌七种单位。
- 主基地生产农民，兵营/马厩/攻城工坊按时代与前置生产军事单位，支持集结点和生产队列取消（取消返还资源）。
- 近战、远程、反骑和轻骑战斗角色；箭塔自动索敌。
- 完整四时代升级（`age.1`–`age.4`）、四个核心科技与科技树前置/解锁；文明被动效果保留。
- 主基地摧毁与队伍胜负；当前 1V1 对局支持完整结算，结果层提供“再来一局 / 查看回放 / 退出游戏”。
- 地图平移、双指缩放、单选、显式框选、移动、攻击、攻击移动、采集、建造、维修、小地图跳转和底部队列操作。
- 底部上下文操作栏支持横向滚动并保留滚动位置；内容溢出时显示“更多 ›”按钮，可按页查看后续命令。
- 支持 1–4 快捷编队：保存当前己方部队、点击召回，并在单位阵亡或快照失效后自动清理成员。
- 已接受的移动、攻击、攻击移动、采集、建造、维修和集结点命令显示不同形状的世界目标标记；生产按钮同时显示兵种角色和成本。选中生产建筑时持续显示集结点小旗和连线；未完工建筑和不支持集结点的建筑由服务端拒绝。
- 建造预览区分越界、静态阻挡、被单位/建筑/资源占用、未解锁和主基地不可建；服务端拒绝保留同一细分原因。
- 研究/升时代区分建筑未完成、已有研究、升级顺序、建筑类型、前置科技、科技已完成、时代不匹配和资源不足；研究期间相关按钮禁用。
- 框选超过 24 个单位时按稳定编号截断并提示；重复实体 ID 会被去重。
- 多单位移动按 `FormationProfile` 分配稳定目标槽位；单单位命令保持精确目标，当前基础队形为 BOX。
- `MovementProfile.occupancy_policy=SHARED_CELL` 时按 `cell_capacity` 做服务端占格预约；当前地面单位单格上限为 4，不再无限叠放。
- 单机对局支持暂停/继续；App 切到后台会自动暂停，后台期间不推进 Tick。Android 返回键先取消当前命令模式，默认状态下进入暂停；暂停层提供“继续作战”和“退出游戏”。联机模式不提供本地暂停。
- 开局界面提供轻松/标准/强硬三档单机 AI；按冻结定位区分四时代主线（`normal`）与低压力/高压力早期决战（`easy`/`hard`），参数由内容包 AIProfile 驱动。
- AI 难度写入本地用户设置，重开和重启后保留；设置文件放在 `user://settings.json`，不包含账号或票据。
- 标准地图使用 BalanceProfile 的 `match_time_limit_ticks`；时限到达后按存活主基地数、主基地生命比例、军事单位价值依次裁决，仍相同则平局。
- 单位职业短标签、建筑名称、阵营旗帜、战斗射线和受击提示。

## 2. Simulation 基线

- 固定 `20 Tick/s`。
- 权威位置使用 `1/1024 cell` 整数量化，不使用渲染帧率或系统时间。
- 命令按服务器序号稳定排序；实体按稳定 `entity_id` 排序。
- `WorldState` 通过固定字段顺序与排序序列化为规范 JSON，并计算 SHA-256。
- 内容来自 `game/godot/data/content_packs/core.base/`，Manifest 文件大小、文件哈希和 root hash 由工具重算。

## 3. 自动验证

```bash
.venv/bin/python tools/validate_content_templates.py
.venv/bin/python tools/test_technology_tree_validation.py
.venv/bin/python tools/build_content_pack.py game/godot/data/content_packs/core.base
.venv/bin/python tools/validate_content_pack.py game/godot/data/content_packs/core.base
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_simulation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_formation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_movement_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_pathfinding_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_time_limit_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_user_settings_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_battle_integration_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_safe_area_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_technology_tree_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_ai_smoke.gd
```

当前结果：

- 2026-12-15 P1-D 四时代收口：内容包版本 `0.2.1`、60 个文件、root hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`；`check_p1d_age_budget.py --strict`、四时代闭环 83 项、双地图 AI smoke、Schema/内容校验、字体 `--check` 和后端 Maven 10 项均通过。
- Schema：22 个 Schema、16 个模板、5 个负向用例通过。
- 内容包：60 个文件，文件哈希、root hash、BalanceProfile/FormationProfile/TechnologyTree 引用和地图尺寸校验通过。
- 字体：498 chars、121632 bytes，`--check` 通过，sha256=`97a6079c465c0db5d7fceaa488119f6d48daa78d60ca69c7fde325d68a6f059c`。
- Simulation：65 项检查通过，覆盖启动、采集、生产、科技、时代、战斗、胜负、检查点 Hash 和命令重放。
- Formation：16 项检查通过；Movement：10 项；Pathfinding：36 项；Combat Targeting：17 项。
- Input Gesture：62 项检查通过。
- Visibility：61 项检查通过，新增 16/24/32/48/64/96 合成地图网格、内存、确定性更新和更新预算。
- Time Limit：24 项检查通过，1v1/4v4 时限分别读取 `12000`/`18000` Tick。
- Technology Tree：22 项检查通过。
- Battle UI/命令集成：100 项检查通过；Replay Playback：15 项；Lobby：69 项。
- 四时代闭环：`run_age_progression_tests.gd` 83 项通过；固定 Seed `20261213`、内容 `0.2.1`，crossroads Tick `10092` 结束，双方 `age.4`，双方建成马厩/攻城工坊并训练重装骑兵/攻城槌，回放检查点及最终 Hash 一致，旧 `0.2.0` Catalog Hash 拒绝。
- AI smoke（内容 `0.2.1`，Mac headless，最终全量门禁日志 `~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`）：crossroads Tick `10092`、p95 `3.252ms`/p99 `8.842ms`/max `17.874ms`；grand frontier Tick `9796`、p95 `4.967ms`/p99 `6.143ms`/max `23.971ms`；两图 `deferred=0`、`searches_per_tick=0.028/0.086`，均达到双方 `age.4`。历史单次日志数值随运行波动，仍均满足预算。三档 AI 矩阵与 OPPO 0.2.1 Replay 证据见 `docs/testing/P1_ACCEPTANCE_REPORT.md`。
- 后端 Maven：10 项测试通过，默认 `simulation_version=0.1.3`。
- 安全区计算：9 项检查通过，覆盖刘海横向 inset、系统手势区域、无效屏幕尺寸和空安全区回退；Battle/Replay HUD 已使用统一安全区布局。
- 当前 0.2.1 双端产物：Android `game/godot/build/android/lobby-20261215-173501/Warfire.apk`（SHA-256 `8b3a220f...`）已在 Xiaomi 完成 Render/Visibility/四时代 UI/战斗维修 QA，并在 OPPO PFVM10 完成当前包 Replay UI 1×/暂停/4×/Seek 复测；iPhone 11 当前安装 Release 配置 QA IPA `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`（SHA-256 `0dae65cc...`，Development 签名，非正式发布包），已自动验证隐藏退出按钮、旧退出区域无响应、QA flag/环境变量/文件桥门禁、进入实战并退出返回大厅（证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`）；上一 Debug IPA `ac095967...` 的冷启动与 Render/Visibility/Age4 UI/P1 Combat/Repair/Local（附加 Zoom/Replay）自动 QA 保留为历史基线（证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`）；真实手指系统手势退出与人工项待确认。旧 Debug IPA `22d83b94...` 的 iPhone 11 人工验收只对应旧 hash。
- 字体子集由 `FONT_MANIFEST.json` 固化字符集/TTF SHA-256，并固定 Noto Sans SC 上游 `v41`；当前为 498 字形、121632 字节（上方已列 SHA-256），历史 476 字形记录仅保留为旧包证据。
- 历史（2026-12-13/14 旧 IPA）：Debug `WARFIRE_LOCAL_QA=1` 真机自动 Smoke 通过，结果 `ok=true`，16 项逻辑检查和 11 张本地 QA 状态截图覆盖：准备层、暂停层、编队保存提示、保存成功、召回成功、阵亡后空编队、非法建造原因、研究进行中提示、未完工集结点拒绝、兵营操作栏/集结点旗帜和采集目标标记；另有时限结算截图验证“退出游戏”。证据目录：`~/.warfire/smoke/ios-reconnect-122430/`。
- 历史（2026-12-13/14 旧 IPA）：Debug `WARFIRE_TIME_LIMIT_QA=1` 在同批旧 IPA 上通过，结果 `ok=true`、`reason=TIME_LIMIT`；结果文件已复制到上述证据目录。
- 历史（2026-12-13 22:33 旧 iOS Debug 构建）：重新执行 `WARFIRE_LOCAL_QA=1`，结果 `ok=true`、`tick=27`、无 failures；准备层、暂停、编队、操作栏溢出、非法建造/研究/集结点和命令标记共 11 张截图写入 `~/.warfire/smoke/p1-ios-touch-20261213/`。这是程序化 UI smoke，不等同于真实手指触控。
- 历史：上一轮 AI 对 AI smoke（加入迷雾与科技树、`simulation_version=0.1.3`，AStarGrid2D）：crossroads 20 Tick 预热后 Tick `3600` 结束，路径请求 235 次、缓存 7,148 次、0 deferred，p95 `1.863ms`、p99 `2.057ms`、max `5.456ms`；grand frontier Tick `3915` 结束，路径请求 437 次、缓存 4,877 次、0 deferred，p95 `2.289ms`、p99 `2.822ms`、max `9.013ms`。CI 同时跑两张图，并断言 `searches_per_tick < 2`、`deferred_per_tick < 0.1`、`deferred_ratio < 0.05`、`p95 < 40ms`、`p99 < 50ms`、`max < 100ms`。
- 历史：iPhone 11 上一 0.1.2 构建：`WARFIRE_RENDER_QA=1` 五次 1 秒采样 FPS `59/60/60/60/60`，最低 `59`、平均 `59.8`；Tick Rate `19.96/s`、结束 Tick 160、实体 19，`ok=true`。真实手指触控矩阵仍未完成；旧的 0.1.1 性能数据仅作历史对照。
- 历史：Xiaomi 25019PNF3C `com.warfire.mobile` 上一 0.1.2 云打包自定义基座（2026-12-14，Android 云端证书）：`WARFIRE_RENDER_QA=1` 实测 120 FPS、19.88 Tick/s、`ok=true`，`simulation_version=0.1.2`；旧基座卡顿已确认由旧 AAR 导致。
- 历史：Xiaomi 25019PNF3C Debug 提交 `c0900e4` 上一 0.1.2 构建：`WARFIRE_RUNTIME_PROBE=1` + `WARFIRE_DRAW_PROBE=1` 实测 120 FPS、Tick Rate 19.8–20.0/s；crossroads 实体 19、Tick 1.5–1.9ms、地图 0.01ms、实体绘制 3.2–3.8ms；grand frontier 实体 49、Tick 2.9–3.2ms、实体绘制 6.0–6.8ms；两张图均 0 deferred、路径峰值 <0.2ms。证据目录：`~/.warfire/smoke/p1-playability-20261214/`。
- 历史：Android 模拟器真实触控：点击“选择农民”、点击食物资源点后，食物从 `300` 增加到 `440`。
- 历史：Xiaomi 25019PNF3C 真机真实触控：启动战斗、点击“选择农民”、点击食物资源后状态显示“采集命令已下达”，食物 `300 -> 330`；随后真实点击“暂停”进入暂停层并点击“继续作战”恢复；框选模式按钮可进入“框选模式：拖动选择己方部队”，`input touchscreen swipe` 释放后选中 1 个农民；默认模式单指拖动只平移镜头，未误发移动命令。证据目录：`~/.warfire/smoke/p1-android-touch-20261213/`（本机证据，不入库）。
- 历史：Android 14 模拟器返回键验证：第一下返回进入暂停层，PID 保持 `2139`、`GodotAppLauncher` 仍为 topResumed，未退出或重建；证据 `~/.warfire/smoke/android-backqa-paused.png`。

## 4. iOS 真机证据（历史旧包 2026-12-13/14；当前 0.2.1 状态见 §3 与验收报告）

- 设备：iPhone 11，arm64，开发签名。
- Godot：`4.8.stable.official.6b1d9928d`，OpenGL ES 3.0。
- 主场景：`game/godot/scenes/game/Battle.tscn`。
- 真机截图：`~/.warfire/smoke/ios-battle-final5.png`（本机证据，不入库）。
- 历史（旧 IPA）真机证据：`~/.warfire/smoke/ios-reconnect-122430/` 下 11 张本地 QA 状态截图、`local_qa_result.json`、Replay QA 两张截图/结果、`time_limit_qa.png` 和 `time_limit_qa_result.json`（本机证据，不入库）。
- 历史（旧 IPA）可见性 QA：`~/.warfire/smoke/p1-visibility-qa-ios-20261214/` 下 `visibility_qa_unknown.png`、`visibility_qa_current.png`、`visibility_qa_explored.png` 和 `visibility_qa_result.json`；结果 `ok=true`、`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`（本机证据，不入库）。
- 中文 UI 使用项目内 Noto Sans SC OFL 子集，iOS 上不再依赖系统字体。

### Android 模拟器证据（历史）

- AVD：`Resizable_Experimental`，arm64 / Android 14。
- 横屏 `2400×1080`，OpenGL ES 3.1。
- 真实触控截图：`~/.warfire/smoke/android-started-final.png`、`~/.warfire/smoke/android-gather-final.png`（本机证据，不入库）。
- `emulate_mouse_from_touch=true` 为移动端按钮必须配置。
- Android 已通过真实触控验证按钮与采集；iOS 的同等触控链路仍需在最终体验时人工确认。
- 开局说明与“开始作战”门槛已加入；阅读期间 AI 和 Tick 不推进。

## 5. 尚未完成

- **P1-A2 程序化双端迷雾 QA 已通过，真实手指矩阵仍待验收**：`VisibilityService`/`TeamObservation` 已接入主视图、小地图、hit-test、命令校验、AI 和网络快照；AIProfile、最后已知敌方建筑位置和优先侦察已接入；Visibility 61 项与 Battle 100 项通过。Android 当前 0.2.1 包与上一轮 iPhone 11 0.2.1 Debug IPA 的 Visibility QA 均为 `ok=true`（iOS 证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/qa-visibility-docs/visibility_qa_result.json`），未知、当前可见和已探索三态截图与小地图一致；真实手指迷雾操作仍待人工/XCUITest。
- **P1-B1/P1-D 四时代闭环已完成自动化验收**：`AGE_PROGRESSION_SPEC.md`、`age.3`/`age.4`、四时代科技/单位/建筑与科技树节点已接入；内容包 60 文件、`0.2.1`、root hash `sha256:c516d5d1...d1913`；标准 1V1 AI 双方达到 `age.4`，马厩/攻城工坊/重装骑兵/攻城槌进入权威状态与回放事件；三档 P1 平衡已于 2026-12-16 冻结（`ai.normal` 四时代主线，`ai.easy`/`ai.hard` 早期决战）；真实多设备/长局产品化验证仍属后续工作。
- **P1-C 战斗/交互契约已完成并执行基础测试**：新增 `docs/gameplay/COMBAT_UX_SPEC.md`，冻结选择面板、目标面板、攻击/攻击移动反馈、小屏动作栏、编队和权威战斗事件的 UI 边界；Battle 100 项、Input Gesture 62 项、Formation 16 项、Combat Targeting 17 项通过，真实手指矩阵仍待人工验收。
- **P1-C 选择/目标信息已实现并通过集成回归**：选择面板增加 `CombatDetail` 行，单位显示生命、角色、攻击、护甲、视野、命令和可见/记忆目标；建筑/资源只在当前可见时显示实时 HP/队列/余量；目标详情统一读取 `TeamObservation`，Battle 100 项通过。
- **P1-D 自动化门槛已通过（2026-12-15，三档平衡于 2026-12-16 冻结）**：固定 Seed `20261213`、内容 `0.2.1`、`simulation_version=0.1.3`；预算 `--strict` 通过，四时代闭环 83 项通过，双地图 AI smoke 均保持 p95 < 40ms / p99 < 50ms / max < 100ms、0 deferred；12000/18000 Tick 时限与研究/升级时间未降低。Android 0.2.1 APK 已在 Xiaomi 完成 Render（120 FPS）/Visibility/四时代 UI/战斗维修 QA，并在 OPPO PFVM10 完成 Replay UI 1×/暂停/4×/Seek 复测；iPhone 11 当前 Release 配置 QA IPA（`0dae65cc...`）已自动验证隐藏退出按钮、旧退出区域无响应、QA 门禁与进入实战返回大厅，上一 Debug IPA（`ac095967...`）的 Render（60 FPS、19.9985 Tick/s）/Visibility/Age4 UI/P1 Combat/Repair/Local（附加 Zoom/Replay）自动 QA 保留为历史基线；真实手指系统手势退出、生命周期/退出确认与 raw 双指硬件触控矩阵仍待人工；三档 AI 矩阵 9 局完成（`ai.normal` 3/3 通过，`ai.easy` 约 Tick 3348/双方 age.3，`ai.hard` 约 Tick 2544/双方 age.2，定位已冻结）；最近完整门禁日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log` 通过。
- **历史：P1-B0 是上一轮自动化基线**：科技树契约、Simulation 65、当轮 Battle 90（当前已为 100）、Technology Tree 22 和双端可见性 QA 证据保留；当前结果以本节及 `P1_ACCEPTANCE_REPORT.md` 为准。
- 历史（上一 Debug IPA）：用户已在 iPhone 11 真实手指验证框选兵力/农民并移动到指定位置；程序化缩放/四角 QA 已通过，但真实双指手势和小屏/大字号“更多”按钮仍需继续验收。
- Android 当前 0.2.1 APK 与上一轮 iOS 0.2.1 Debug IPA 执行 `WARFIRE_ZOOM_QA=1` 通过：Android viewport `1600×720`、min `0.7760`、max `2.4`；iOS viewport `1558×720`、min `0.7308`、max `2.4`；两端均保存 min/max、四个地图角点、四个 AABB 边界和主相机左移截图，`zoom_qa_result.json` 为 `ok=true`，证据 `~/.warfire/smoke/p1-zoom-current7-20261214/` 与 `~/.warfire/smoke/p1-zoom-current7-ios-20261214/`。这是程序化相机验证，真实双指手势矩阵仍需人工/XCUITest；迷雾三态证据见上一条。
- 历史（旧 Debug IPA）：回放命令重放与关键检查点 Hash 已自动对拍；iPhone 11 自动 QA 已验证播放、4× 倍速和 Seek UI，真实手指拖拽/按钮触控仍待人工确认。当前 0.2.1 APK 的 Replay UI 真机复测结果见 §3 与 `P1_ACCEPTANCE_REPORT.md`。
- 基础占格预约、短距离局部避让、卡住重寻路、AStarGrid2D 多目标寻路、路径缓存/Navigation Revision、每 Tick 请求预算和静态地形纹理预渲染已实现；复杂动态障碍、Flow Field 和 iPhone 当前构建的真机性能/触控矩阵仍未完成。
- 三档 P1 平衡已冻结（2026-12-16，不改内容/AIProfile/阈值/产物）；正式发布级长时压力测试、真实手指人工项与正式 Distribution 包仍未完成。比赛时限与平局裁决已完成。
- 2026-12-15 ADR-0013 起，客户端改为 Godot 完整 App；原 iOS uni-app x Engine-resident 宿主记录归档，不再作为当前构建或验收路径。当前大厅返回、安卓/iOS 独立导出与未完成人工项见 `docs/testing/P0_NATIVE_INTEGRATION.md`。
