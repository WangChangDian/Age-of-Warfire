# P1 单机核心垂直切片

**状态：开发中，可体验版已完成第一轮闭环。**

## 1. 当前可玩范围

- 1V1 本地对局：玩家 1 为人类，玩家 2 为命令式 AI。
- 第一张旋转对称地图：`map.warfire_crossroads`，食物、木材、黄金三类资源。
- 农民采集、资源交付、住房人口、主基地、兵营和箭塔建造。
- 农民、剑士、长枪兵、弓箭手、轻骑兵五种单位。
- 主基地生产农民，兵营生产军事单位，支持集结点和生产队列取消（取消返还资源）。
- 近战、远程、反骑和轻骑战斗角色；箭塔自动索敌。
- 时代一到时代二升级、改良工具科技和文明被动效果。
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
- 开局界面提供轻松/标准/强硬三档单机 AI；只调整 AI 决策间隔、目标农民数和首次进攻门槛。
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
  --script res://tests/run_ai_smoke.gd
```

当前结果：

- Schema：20 个 Schema、14 个模板、3 个负向用例通过。
- 内容包：43 个文件，文件哈希、root hash、BalanceProfile/FormationProfile 引用和地图尺寸校验通过。
- Simulation：63 项检查通过，覆盖启动、主基地到敌方主基地可达性、采集、生产、队列取消/退款、住房、维修、科技、时代、兵营、箭塔、集结点、战斗、胜负、多检查点 Hash，以及“录制命令 → 按 Tick 重放 → 检查点 Hash 对拍”。
- Formation：16 项检查通过，覆盖 4 单位独立槽位、稳定实体 ID 映射、命令顺序不影响分配、单单位精确目标和事件记录。
- Movement：10 项检查通过，覆盖共享格容量 4、无超容量叠放、阻塞局部避让、实体总数守恒和稳定事件。
- Pathfinding：32 项检查通过，覆盖 AStarGrid2D 直接路径、64×64 对角长路径、单目标相邻路径、建筑多目标相邻路径、缓存命中、Navigation Revision 失效、每 Tick 32 次路径请求 + 64 次目标搜索预算和多单位延迟重试。
- Combat Targeting：17 项检查通过，覆盖空闲单位自动索敌、远距离 ATTACK 路径与伤害、ATTACK_MOVE 索敌，以及 64×64 跨地图 ATTACK。
- Input Gesture：62 项检查通过，覆盖单指拖动/远距离抬手/回拖不误发移动、双指不误发、第二次 pinch 不回弹、双指中点锚定、边界处 active pinch 不漂移、两指 1:1 平移、单指移动缩放、单指快速拖动惯性、最小/最大缩放不漂移、HUD 可玩区域内的最小缩放取景、微/小/中/大/巨型地图尺寸矩阵、小地图视野框几何、最大缩放四角居中且不会把地图拖成全黑、短点击仍发命令、鼠标拖动与点击，以及地图外 MOVE 的 `INVALID_TARGET_CELL` 拒绝。
- 战斗反馈：选中部队的攻击目标会显示目标环/连线，选择面板显示“交战 N · 目标生命”。
- 寻路性能回归：2048 node/Tick 方案在 64×64 上会使长路径永久 `DEFERRED`（1v1 AI 3000 Tick 未结束、18,940 deferred）；已改为 AStarGrid2D，当前 Grand Frontier 1v1 AI 在 Tick 2468 正常结束、0 deferred。
- Time Limit：23 项检查通过，覆盖时限加载、基地生命比例、主基地数量、军事价值、平局、快照字段和结果原因。
- User Settings：5 项检查通过，覆盖难度持久化、非法值拒绝、未知设置保留和文件创建。
- Battle UI/命令集成：84 项检查通过，覆盖准备界面、AI 难度、兵种角色标签、场景启动、暂停/继续、Android 返回键命令取消/暂停语义、暂停退出入口、结算层退出入口、初始选择、框选、小地图、上下文操作栏横向滚动/“更多”入口/手势隔离、1–4 编队保存/召回/失效清理、选择上限与去重、资源点击、命令目标标记及其过期、建造预览细分诊断/确认、训练、生产取消、研究/升时代失败诊断、回到基地、受击提示、战斗特效路径、胜负/平局原因、时限指标明细和作战时长结算层。
- 安全区计算：9 项检查通过，覆盖刘海横向 inset、系统手势区域、无效屏幕尺寸和空安全区回退；Battle/Replay HUD 已使用统一安全区布局。
- 最新 local-only iOS Debug IPA：`game/godot/build/ios/dev-reconnect-20261213-122330/Warfire.ipa`；已签名并安装到 iPhone 11。
- 字体子集由 `FONT_MANIFEST.json` 固化字符集/TTF SHA-256，并固定 Noto Sans SC 上游 `v41`；`tools/build_ui_font_subset.py --check` 可离线验证，当前 450 字形、107828 字节。
- Debug `WARFIRE_LOCAL_QA=1` 真机自动 Smoke 通过，结果 `ok=true`，16 项逻辑检查和 11 张本地 QA 状态截图覆盖：准备层、暂停层、编队保存提示、保存成功、召回成功、阵亡后空编队、非法建造原因、研究进行中提示、未完工集结点拒绝、兵营操作栏/集结点旗帜和采集目标标记；另有时限结算截图验证“退出游戏”。证据目录：`~/.warfire/smoke/ios-reconnect-122430/`。
- Debug `WARFIRE_TIME_LIMIT_QA=1` 在同一最新 IPA 上通过，结果 `ok=true`、`reason=TIME_LIMIT`；结果文件已复制到上述证据目录。
- 当前 iOS Debug 构建（2026-12-13 22:33）重新执行 `WARFIRE_LOCAL_QA=1`，结果 `ok=true`、`tick=27`、无 failures；准备层、暂停、编队、操作栏溢出、非法建造/研究/集结点和命令标记共 11 张截图写入 `~/.warfire/smoke/p1-ios-touch-20261213/`。这是程序化 UI smoke，不等同于真实手指触控。
- AI 对 AI smoke（`simulation_version=0.1.2`，AStarGrid2D）：crossroads 20 Tick 预热后 Tick `2541` 结束，路径请求 258 次、缓存 1,092 次、0 deferred，p95 `0.523ms`、p99 `1.061ms`、max `4.732ms`；grand frontier Tick `2468` 结束，路径请求 367 次、缓存 2,895 次、0 deferred，p95 `0.730ms`、p99 `1.480ms`、max `8.408ms`。CI 同时跑两张图，并断言 `searches_per_tick < 2`、`deferred_per_tick < 0.1`、`deferred_ratio < 0.05`、`p95 < 40ms`、`p99 < 50ms`、`max < 100ms`。
- iPhone 11 当前 0.1.2 构建：`WARFIRE_RENDER_QA=1` 五次 1 秒采样 FPS `59/60/60/60/60`，最低 `59`、平均 `59.8`；Tick Rate `19.96/s`、结束 Tick 160、实体 19，`ok=true`。真实手指触控矩阵仍未完成；旧的 0.1.1 性能数据仅作历史对照。
- Xiaomi 25019PNF3C `com.warfire.mobile` 云打包自定义基座（2026-12-14，Android 云端证书）：`WARFIRE_RENDER_QA=1` 实测 120 FPS、19.88 Tick/s、`ok=true`，`simulation_version=0.1.2`；旧基座卡顿已确认由旧 AAR 导致。
- Xiaomi 25019PNF3C Debug 提交 `c0900e4` 当前构建：`WARFIRE_RUNTIME_PROBE=1` + `WARFIRE_DRAW_PROBE=1` 实测 120 FPS、Tick Rate 19.8–20.0/s；crossroads 实体 19、Tick 1.5–1.9ms、地图 0.01ms、实体绘制 3.2–3.8ms；grand frontier 实体 49、Tick 2.9–3.2ms、实体绘制 6.0–6.8ms；两张图均 0 deferred、路径峰值 <0.2ms。证据目录：`~/.warfire/smoke/p1-playability-20261214/`。
- Android 模拟器真实触控：点击“选择农民”、点击食物资源点后，食物从 `300` 增加到 `440`。
- Xiaomi 25019PNF3C 真机真实触控：启动战斗、点击“选择农民”、点击食物资源后状态显示“采集命令已下达”，食物 `300 -> 330`；随后真实点击“暂停”进入暂停层并点击“继续作战”恢复；框选模式按钮可进入“框选模式：拖动选择己方部队”，`input touchscreen swipe` 释放后选中 1 个农民；默认模式单指拖动只平移镜头，未误发移动命令。证据目录：`~/.warfire/smoke/p1-android-touch-20261213/`（本机证据，不入库）。
- Android 14 模拟器返回键验证：第一下返回进入暂停层，PID 保持 `2139`、`GodotAppLauncher` 仍为 topResumed，未退出或重建；证据 `~/.warfire/smoke/android-backqa-paused.png`。

## 4. iOS 真机证据

- 设备：iPhone 11，arm64，开发签名。
- Godot：`4.8.stable.official.6b1d9928d`，OpenGL ES 3.0。
- 主场景：`game/godot/scenes/game/Battle.tscn`。
- 真机截图：`~/.warfire/smoke/ios-battle-final5.png`（本机证据，不入库）。
- 最新真机证据：`~/.warfire/smoke/ios-reconnect-122430/` 下 11 张本地 QA 状态截图、`local_qa_result.json`、Replay QA 两张截图/结果、`time_limit_qa.png` 和 `time_limit_qa_result.json`（本机证据，不入库）。
- 中文 UI 使用项目内 Noto Sans SC OFL 子集，iOS 上不再依赖系统字体。

### Android 模拟器证据

- AVD：`Resizable_Experimental`，arm64 / Android 14。
- 横屏 `2400×1080`，OpenGL ES 3.1。
- 真实触控截图：`~/.warfire/smoke/android-started-final.png`、`~/.warfire/smoke/android-gather-final.png`（本机证据，不入库）。
- `emulate_mouse_from_touch=true` 为移动端按钮必须配置。
- Android 已通过真实触控验证按钮与采集；iOS 的同等触控链路仍需在最终体验时人工确认。
- 开局说明与“开始作战”门槛已加入；阅读期间 AI 和 Tick 不推进。

## 5. 尚未完成

- 用户已在 iPhone 11 真实手指验证框选兵力/农民并移动到指定位置；程序化缩放/四角 QA 已通过，但真实双指手势和小屏/大字号“更多”按钮仍需继续验收。
- 当前 Android/iOS Debug 构建执行 `WARFIRE_ZOOM_QA=1` 通过：Android viewport `1600×720`、min `0.7760`、max `2.4`；iOS viewport `1558×720`、min `0.7308`、max `2.4`；两端均保存 min/max、四个地图角点、四个 AABB 边界和主相机左移截图，`zoom_qa_result.json` 为 `ok=true`，证据 `~/.warfire/smoke/p1-zoom-current7-20261214/` 与 `~/.warfire/smoke/p1-zoom-current7-ios-20261214/`。这是程序化相机验证，真实双指手指矩阵仍需人工/XCUITest。
- 回放命令重放与关键检查点 Hash 已自动对拍；iPhone 11 自动 QA 已验证播放、4× 倍速和 Seek UI，真实手指拖拽/按钮触控仍待人工确认。
- 基础占格预约、短距离局部避让、卡住重寻路、AStarGrid2D 多目标寻路、路径缓存/Navigation Revision、每 Tick 请求预算和静态地形纹理预渲染已实现；复杂动态障碍、Flow Field 和 iPhone 当前构建的真机性能/触控矩阵仍未完成。
- 战争迷雾、平衡冻结和正式发布级长时压力测试不在本轮可体验版范围内；比赛时限与平局裁决已完成。
- iOS uni-app x 正式宿主返回大厅仍为发布前集成项。
