# P4 回放播放基线

> 状态：本地回放数据加载、Seek、播放/暂停、倍速和基础回放 UI 已实现并在 iPhone 11 自动 QA 通过；Headless 延迟观战流已接入，观战 UI 尚未实现。
> 依赖：`WarfireReplayRecorder` 的固定 Tick 命令记录与 Checkpoint Hash。

## 1. 当前能力

- 本地对局结束自动写入 `user://local_match_replay.json`。
- 回放加载时校验 `simulation_version`、内容 Catalog Hash、Header 中的内容版本、地图和玩家 Roster。
- 2026-12-14 起 `simulation_version=0.1.3`（科技树/时代前置 + AStarGrid2D 寻路 + 静态地形纹理）；2026-12-15 内容包升为 `0.2.1`（Catalog Hash `sha256:c516d5d1...d1913`）后，旧 `simulation_version`、旧内容版本或旧 Catalog Hash（含 `0.2.0` `sha256:0ba3248b...bcc8fe`）回放都会被拒绝，错误提示 `re-record required`；需重新录制，不能静默迁移。
- 自动检查点覆盖 `match_start`、`age_researched:age.2/3/4`、`building_completed:*`、`main_base_destroyed` 和 `match_end`；检查点在 Tick 末统一写入，避免同 Tick 系统顺序造成 Hash 偏差。
- Server Match End 回调同时携带 replay format/hash/size/duration；Backend 写入 `replay_asset` 目录并标记 Match replay READY（当前存储标识为 SERVER_LOCAL）。
- 参与者可通过 `GET /api/v1/matches/{matchId}/replay` 读取回放元数据；非参与者返回 403，`SERVER_LOCAL` 文件不暴露路径和下载 URL。
- `WarfireReplayPlayback` 可以从 Tick 0 重建，并按记录的命令 Tick 重放。
- `seek_to_tick()` 支持从前一权威起点重建到目标 Tick；Checkpoint Hash 用于验证。
- `Replay.tscn` 提供：
  - 播放/暂停；
  - 1×、2×、4×速度；
  - 拖动进度条 Seek；
  - 时间/Tick 显示；
  - 战场与小地图重绘；
  - 返回 Battle 场景。
- Headless Server 接受独立 `SPECTATOR` Join Ticket，默认生成 60 秒延迟的双方完整视图；观战连接不进入 Ready 集合，不影响比赛开局。
- 观战者发送 `MATCH_READY` 或 `COMMAND` 均返回 `SPECTATOR_READ_ONLY`；延迟快照包含 `server_tick`、`delay_ticks` 和对应历史状态 Hash。
- Spring Boot 新增 `GET /api/v1/rooms/{roomId}/spectator-ticket`；仅 Room `IN_MATCH` 后可签发，认证非成员可调用。

## 2. 自动验证

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_replay_playback_tests.gd

WARFIRE_REPLAY_PATH=/tmp/warfire-replay-fixture.json \
  /Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --scene res://scenes/game/Replay.tscn --quit-after 5

./tools/run_network_spectator_smoke.sh
```

## 3. 当前结果

- `run_replay_playback_tests.gd`：15 项通过。
  - 内容加载、原始对局启动与命令、回放加载、Seek 到 Checkpoint、Hash 一致和 Seek 回 Tick 0；
  - 120 FPS 下 1×/4× 时钟推进、分数余量与最大 Tick 截断；
  - 旧 `0.2.0` Catalog Hash 回放拒绝并提示重录。
- `run_age_progression_tests.gd`：83 项通过；固定 Seed 对局与命令回放的每个自动检查点 Hash 对拍一致，最终 Hash 一致；日志 `~/.warfire/smoke/p1d-age-progression-20261215.log`。
- Replay 场景 UI Headless Smoke：场景加载、回放文件解析、控件构建通过，无脚本错误。
- 观战 Smoke：两名玩家 + 一名观战者通过 21 项检查；观战者延迟 2 秒接收完整双方视图，Ready/命令只读拒绝，比赛仍由两名玩家正常开局。
- 真实控制面链路 Smoke：Spring Boot 为认证非成员签发 `SPECTATOR` 票据，Agent 启动 Headless Server；观战客户端通过 21 项检查，`active=1` 且不影响双玩家开局。
- iPhone 11 Debug `WARFIRE_REPLAY_QA=1`：Local QA 先以固定 Seed 生成 120 Tick 干净回放夹具；Replay 场景实际播放推进、切到 4×、Seek 到 Tick 60，结果 `ok=true`。证据：`~/.warfire/smoke/ios-reconnect-122430/replay_qa_result.json`、`replay_qa_start.png`、`replay_qa_mid.png`。
- Xiaomi 真机高帧率回放复测（`037b1d00...` APK）：进入 `Tick 0/2255` 回放，1× 推进到 `Tick 51/2255`，暂停停在 `Tick 59`，4× 推进到 `Tick 267`，Seek 到 `Tick 597/2255`；证据 `~/.warfire/smoke/android-p1-supplement-20261215/13..18-replay-*.png` 与 `EVIDENCE.md`。

## 4. 当前限制

- Replay UI 已通过 iPhone 11 自动播放/倍速/Seek 截图验收；播放、速度按钮和滑杆的真实手指触控仍需人工确认。
- 远程 Match 的回放已登记元数据，但文件仍在 Server 本机，尚未上传 OSS 或由客户端按 Match ID 下载。
- Seek 当前从头重建，尚未使用关键帧缓存；大回放需要 Keyframe Index。
- 回放兼容矩阵、旧 Simulation Runtime、观战 UI、观战 OSS/CDN 分发、带宽预算和真机观战尚未实现；服务端默认 60 秒延迟与 Headless Smoke 已完成。
