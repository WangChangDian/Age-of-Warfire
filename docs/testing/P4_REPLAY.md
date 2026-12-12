# P4 回放播放基线

> 状态：本地回放数据加载、Seek、播放/暂停、倍速和基础回放 UI 已实现。
> 依赖：`WarfireReplayRecorder` 的固定 Tick 命令记录与 Checkpoint Hash。

## 1. 当前能力

- 本地对局结束自动写入 `user://local_match_replay.json`。
- 回放加载时校验 `simulation_version`、内容 Catalog Hash、地图和玩家 Roster。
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

## 2. 自动验证

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_replay_playback_tests.gd

WARFIRE_REPLAY_PATH=/tmp/warfire-replay-fixture.json \
  /Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --scene res://scenes/game/Replay.tscn --quit-after 5
```

## 3. 当前结果

- `run_replay_playback_tests.gd`：8 项通过。
  - 内容加载；
  - 原始对局启动与命令；
  - 回放加载；
  - Seek 到 Checkpoint；
  - 回放状态 Hash 与原始 Checkpoint 一致；
  - Seek 回 Tick 0。
- Replay 场景 UI Headless Smoke：场景加载、回放文件解析、控件构建通过，无脚本错误。

## 4. 当前限制

- Replay UI 尚未做 iPhone/Android 真机触控验收。
- 远程 Match 的回放已登记元数据，但文件仍在 Server 本机，尚未上传 OSS 或由客户端按 Match ID 下载。
- Seek 当前从头重建，尚未使用关键帧缓存；大回放需要 Keyframe Index。
- 回放兼容矩阵、旧 Simulation Runtime、观战实时流和 60 秒延迟尚未实现。
