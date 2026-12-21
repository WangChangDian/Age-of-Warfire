# PERFORMANCE_BUDGET：性能基线与预算管理

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 下文保留 P1 过渡/旧 0.2.1 的已测性能与 20 Tick/s 基线（历史测量不改写）；TARGET 最终服务端为 Java 21/Netty/纯 Java Simulation Core，30 Tick/s 与 15 Hz 增量快照为初始性能测试基线，吞吐/容量/GC/ECS 规格为 UNSET，须压测与迁移专项验收（ADR-0015）。旧 4V4 数据仅 Legacy 回归；TARGET 指标为 3V3/600 人口/800 实体压力档，不设胜率门禁。

**级别：MUST**
**原则：性能数字必须来自目标设备与固定场景测量，不得靠臆测设定。**

> P1-D 的四时代闭环、客户端/模拟寻路门槛、双端证据和回放要求见 `docs/testing/REGRESSION_TESTS.md`、`docs/testing/QUALITY_GATES.md` 与 `docs/STATUS.md`；本文件保留历史测量基线，当前 `0.2.1` 固定场景基线见 §7.1。

## 1. 已有项目基线

总蓝图第14章当前目标：客户端目标 60 FPS，低端设备另定义降级标准；P1 过渡服务器 20 Tick/s（p95 < 40 ms、p99 <= 50 ms）；TARGET 30 Tick/s 与 15 Hz 增量快照为初始性能测试基线，单位/人口/实体规模按 3V3、600 人口设计基线与 800 实体压力档压测，最终阈值 UNSET。以上均为初始验收目标，必须由真实压测持续校准。

## 2. 设备分档

项目建立真实测试设备清单，至少分：

- Low：目标支持范围内性能最弱的设备/系统版本。
- Mid：主流设备。
- High：高性能设备。

每条记录设备 SoC/GPU/内存、OS、屏幕分辨率、刷新率、电源/温度状态和 Godot build。不得只用开发 Mac 或模拟器代替移动真机。

## 3. 固定负载场景

- 空场景/基础地图；
- 最大目标地图尺寸与装饰密度；
- 100/200/300 单位阶梯；
- 集中战斗与密集弹道/VFX；
- 大片森林/水体/天气；
- 多人比赛网络状态更新；
- 观战和回放 Seek；
- 地图加载、切换、退出和内存释放。

## 4. 必采指标

客户端：FPS、Frame Time p50/p95/p99、CPU/GPU frame time、内存峰值、纹理内存、Draw Calls、透明混合/粒子负载、加载耗时、卡顿和崩溃。

服务端：Tick p50/p95/p99、Tick Overrun、活跃实体数、每 Tick 寻路次数、命令队列长度、快照字节、CPU/内存、GC/分配热点（若适用）。

内容工具：地图打开/保存耗时、Tile 更新耗时、Scatter 生成耗时、Validator 耗时、WCP 打包耗时、Catalog/哈希耗时。

## 5. 预算设定和变更

- 每个质量等级 Low/Medium/High 对粒子、环境动画、阴影、透明层、装饰密度和 LOD 定义单独预算。
- 预算值需在 `performance_profiles.json` 里集中维护，并记录设备与场景依据。
- 修改预算必须附对比报告；不能仅通过放宽阈值让回归通过。
- 新增昂贵效果要测空载、单体和并发峰值，记录边际成本。
- 性能不达标优先优化/降级表现，不得改变权威模拟结果。

## 6. 验收原则

性能报告必须显示测试设备、环境、地图/内容哈希、单位数量、画质档、预热时间、运行时长、统计分位数和原始日志。缺少目标设备的测试标记为未完成，不得写为通过。

## 7. 当前 P1 寻路基线（2026-12-13）

固定场景：

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot --script res://tests/run_ai_smoke.gd
```

Mac Godot `4.8.stable.official.6b1d9928d`，`simulation_version=0.1.2`，20 Tick 预热后测量；预热首 Tick 不进入分位数。

> 0.1.3 科技树改动后的 Mac headless AI smoke 曾得到：crossroads Tick 3600、p95 `1.863ms`、p99 `2.057ms`、max `5.456ms`；grand frontier Tick 3915、p95 `2.289ms`、p99 `2.822ms`、max `9.013ms`。P1-B1 内容 `0.2.0` 与下表 0.1.2 数据仅保留为历史基线。

### 7.1 当前 `0.2.1` 四时代固定场景基线（2026-12-15）

固定 Seed `20261213`、`simulation_version=0.1.3`、内容 `0.2.1`（Catalog Hash `sha256:c516d5d1...d1913`），Mac Godot `4.8.stable` headless，20 Tick 预热：

| 指标 | crossroads 1v1 (48×48) | grand frontier 1v1 (64×64) |
|---|---:|---:|
| 结束 Tick | 10092 | 9796 |
| 路径请求 | 287 | 839 |
| AStarGrid2D 目标搜索 | 1373 | 3738 |
| 缓存命中 | 9215 | 8340 |
| 每 Tick 路径请求 | 0.028 | 0.086 |
| Deferred | 0 | 0 |
| Tick p95 | 3.279ms | 5.050ms |
| Tick p99 | 8.971ms | 6.197ms |
| Tick max | 24.363ms | 23.493ms |

两局均由 `BASE_DESTROYED` 结束，双方达到 `age.4`；日志 `~/.warfire/smoke/p1d-ai-smoke-crossroads-20261215.log`、`~/.warfire/smoke/p1d-ai-smoke-grand-frontier-20261215.log`。门禁仍为 `searches_per_tick < 2`、`deferred_per_tick < 0.1`、`deferred_ratio < 0.05`、`p95 < 40ms`、`p99 < 50ms`、`max < 100ms`。

| 指标 | 优化前 | 当前 crossroads | 当前 grand frontier |
|---|---:|---:|---:|
| 结束 Tick | 2546 | 2541 | 2468 |
| 路径请求 | 27,630 | 258 | 367 |
| AStarGrid2D 内部目标搜索 | — | 1,602 | 2,240 |
| 每 Tick 路径请求 | 10.85 | 0.102 | 0.149 |
| 路径缓存命中 | 0（无缓存） | 1,092 | 2,895 |
| Deferred | — | 0 | 0 |
| 峰值请求/Tick | — | 8 | 9 |
| 预热首 Tick | 未采集 | 0.088ms | 0.146ms |
| Tick p95 | 未采集 | 0.523ms | 0.730ms |
| Tick p99 | 未采集 | 1.061ms | 1.480ms |
| Tick max | 537–944ms 单次寻路异常值 | 4.732ms | 8.408ms |

当前实现：

- 寻路改用 Godot `AStarGrid2D`（C++），64×64 长路径单次约 0.1ms；不再使用 GDScript 二叉堆 A* 的逐节点排序。
- 保留确定性预算：32 个路径请求/Tick、64 个内部目标搜索/Tick；超出才 `DEFERRED`，并由调用方下一 Tick 重试。
- 建筑路径一次多目标搜索；相邻路径一次带目标谓词的搜索。
- 48×48 与 64×64 固定场景都进入 CI；同时断言 `searches_per_tick < 2`、`deferred_per_tick < 0.1`、`deferred_ratio < 0.05`、Tick `p95 < 40ms`、`p99 < 50ms`、`max < 100ms`。

> 2026-12-14 之前的 2048 node/Tick 方案已在 64×64 上被证伪：长路径每次从起点重跑，2048 节点永远到不了终点，1v1 AI 3000 Tick 仍未结束且产生 18,940 次 deferred。该方案已移除，不能回退。

静态地图绘制：

- 地形、地形装饰一次性渲染到 `ImageTexture`，战斗内只绘制一张纹理；地图绘制从约 125ms/次降到约 0.01ms/次。
- 地形纹理只包含静态地表；资源、建筑、单位、选择和战斗特效仍按实体实时绘制。
- 纹理按 1.5× 渲染并在 4096 上限内自适应缩放；当前 48×48 约 11MB、64×64 约 20MB。

Xiaomi 25019PNF3C Debug 真机（2026-12-14，3200×1440，`WARFIRE_RUNTIME_PROBE=1` + `WARFIRE_DRAW_PROBE=1`）：

| 指标 | crossroads | grand frontier |
|---|---:|---:|
| FPS | 120 | 119–121 |
| Tick Rate | 19.85–20.00/s | 19.77–20.00/s |
| 实体数 | 19 | 49 |
| 模拟 Tick | 1.5–1.9ms | 2.9–3.2ms |
| 单帧模拟 | 0.24–0.31ms | 0.48–0.52ms |
| 地图绘制 | 0.01ms | 0.01ms |
| 实体绘制 | 3.2–3.8ms | 6.0–6.8ms |
| 路径峰值 | 0.199ms | 0.149ms |
| Deferred | 0 | 0 |

该结果证明当前 Debug 构建在 Xiaomi 上已恢复 120 FPS / 20 Tick 实时。

iPhone 11 当前 0.1.2 构建（`WARFIRE_RENDER_QA=1`，5 次 1 秒采样，crossroads）：

| 指标 | 结果 |
|---|---:|
| FPS 采样 | 59 / 60 / 60 / 60 / 60 |
| FPS 最低 / 平均 | 59.0 / 59.8 |
| Tick Rate | 19.96/s |
| 结束 Tick | 160 |
| 实体 | 19 |
| 判定 | `ok=true` |

结论：iPhone 11 当前构建已回到 60 FPS 满帧、20 Tick 实时。旧的 0.1.1 数据（p95 2.5–4.5ms、max 60–85ms）仅作历史对照。**真实手指触控矩阵仍未完成**，不能把程序化 render QA 当作触控验收。
