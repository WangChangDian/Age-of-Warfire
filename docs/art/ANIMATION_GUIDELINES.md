# ANIMATION_GUIDELINES：动画规范

> **M0 状态（2026-12-21，TARGET / LEGACY）：** TARGET 正式动画服务于 2.5D Blender 8 方向预渲染（N/NE/E/SE/S/SW/W/NW）与局部 Team Color Mask；P0 前不批量生产/冻结风格，旧矢量 `temperate_v1` 保留 LEGACY/Development Fallback。动画只是表现，固定 Tick/伤害/移动/回放均由权威 Simulation 决定（ADR-0019/0023）。


**级别：MUST**
**原则：动画是表现，不是权威模拟。**

## 1. 动画数据

每个动画定义必须明确：`animation_id`、所属 `asset_id`、状态、帧序列/时间轴、帧时长、循环方式、动画锚点、方向、事件标记和 LOD 策略。不得只依赖命名猜测动画状态。

## 2. 单位状态

单位至少按实际支持的玩法定义待机、移动、攻击起手/执行/恢复、受击、死亡、建造/采集等状态。没有实际动画资源时允许使用批准的静态或通用占位表现，但正式发布前不得以错误动画状态误导玩家。

动画状态由权威实体状态和权威事件驱动。动画播放时间不得决定攻击命中、移动距离、伤害、冷却、采集完成或技能持续时间。

## 3. 帧率与时间

- 动画以时间轴/帧时长配置，渲染帧率独立。
- 手绘序列动画可从 8–16 fps 的视觉采样范围起步；快速动作/特效可尝试更高采样，但必须以视觉测试和包体/内存测量为准。这些是制作参考，不是所有动画统一硬编码。
- 关键逻辑时间由 Tick/Simulation 配置；动画可以插值或延迟表现，但不得反向影响服务器。
- 循环动画首尾要自然衔接；攻击/死亡等一次性动作需定义中断、队列和优先级。

## 4. 方向与镜头

- 斜 45°视角下，单位方向集应保持一致；首期可根据资源量定义 4 向或 8 向规范，最终以设备视图和作战可读性验证后冻结。
- 不允许同一个单位的方向帧采用不一致的缩放、锚点或光照。
- 选中、受击和阵营提示可由通用表现层叠加，不要求所有文明重新绘制全部 UI 状态。

## 5. 动画层次和性能

- 优先复用 AnimationPlayer/SpriteFrames/共享动画定义。
- 不为大量单位创建过度复杂的独立状态机；状态图应可复用。
- 远景单位可降低动画帧数或使用低成本循环；离屏实体可暂停非关键表现。
- 相同动画资源应共享，不要为每个单位实例复制完整纹理。
- 动画事件仅触发声音/视觉反馈；若游戏逻辑需要事件，必须由 Simulation 单独产生并同步。

## 6. 验收

- [ ] 动画 ID、帧、时长和循环定义完整。
- [ ] 锚点在所有帧稳定。
- [ ] 方向、尺度和光照一致。
- [ ] 逻辑行为不依赖动画帧事件。
- [ ] 标准 RTS 缩放能识别状态。
- [ ] 远景和低画质有降级策略。
- [ ] 移动端 CPU/GPU/内存指标在预算内。

## 7. 2026-12-17 视觉/音频第三批阶段 3 实施记录（历史基线，非规范）

> 以下为阶段 3 当时仅 3 个关键单位具备 3 帧序列的历史状态；当前 7 个单位全量动画以 §8 为准。

- 当前 3 帧关键单位序列（农民、剑士、弓箭手）的 `idle`/`move`/`attack` 在 medium/high 保持完整帧序，low 回退到单帧待机；重骑、攻城槌等非关键状态仍为单帧，不声称全部状态已逐帧化。表现层 `UNIT_ANIMATION_REDRAW_USEC=100000` 仅在存在可见动画单位、画质非 low 且 `reduce_motion=false` 时按 100 ms 上限请求重绘，不改变 Simulation Tick、命令或回放。
- `reduce_motion=true` 固定首帧并关闭动态受击/箭矢高亮/脉冲扩散；普通移动、选择和命令仍保持 48 px 逻辑触控与确定性结果。测试覆盖序列选择、单帧 low 回退、reduce_motion 首帧保持与不推进模拟。
- 桌面 1280×720 与 960×540 观测到 12 个可见动画单位，30 帧平均帧耗时 7.50 / 8.12 ms（仅桌面观测）；真机动画观感、像素密度与 CPU/GPU/内存预算仍待最终阶段人工验收，证据见 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/EVIDENCE.md`。

## 8. 2026-12-18 视觉/音频第三批阶段 1 全单位动画序列实施记录（非规范）

- 当前 `temperate_v1` 图集的 7 个单位（villager、swordsman、archer、spearman、light_cavalry、heavy_cavalry、siege_ram）均具备完整正式动画组：`idle`/`move`/`attack` 各 3 帧、`hit`/`death` 各 2 帧；农民另有 `gather` 3 帧，共 **36 个动画组、94 个单位帧**。每组在 `ART_MANIFEST.json` 中记录 `animation_group_id`、`animation_frame`（0..N）与 `frame_duration_ms`，帧 ID 使用稳定顺序（首帧 `unit.<name>.<state>`、后续 `.b`/`.c`），不同帧的矢量主体哈希互不相同，避免重复帧冒充动画。
- 帧时长按状态统一为 `idle 380 ms`、`move 150 ms`、`attack 120 ms`、`gather 220 ms`、`hit 140 ms`、`death 260 ms`；同组保持相同 `render_anchor=[0.5,0.88]`、缩放与 `visual_profile_id`，因此状态切换不引起角色跳位。动画是纯表现：由权威实体状态/事件选择状态与序列，按实体 ID 与表现时钟确定相位，只触发重绘，不改变 Simulation Tick、伤害、移动、资源、胜负或回放。
- 降级与回退：low 画质通过 `unit_asset_for_definition(..., "low")` 回退为单帧待机；medium/high 播放正式序列，`UNIT_ANIMATION_REDRAW_USEC=100000` 仅在存在可见动画单位、画质非 low 且 `reduce_motion=false` 时请求重绘；`reduce_motion=true` 固定首帧并关闭动态命中/高亮。未知 `visual_profile_id` 继续由 Battlefield 程序化绘制回退，单帧缺失也有安全回退路径。
- 自动验证：Art Pipeline 3932 checks（173 帧、36 组、帧时长/顺序/唯一性/锚点与 LOD）、Battle Integration 243 checks（7 单位序列选择、low 单帧、2 帧死亡反馈、事件与瞬态过期不触模拟）；1280×720/960×540 的 `units-idle`/`units-move`/`units-attack` 与 `worker-gather-1..3` 截图归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/`。真机动画观感、像素密度与 CPU/GPU 预算仍待最终人工验收，桌面截图不写成真机通过。
